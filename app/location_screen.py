"""Location screen for a map pin: which mapped layers the site falls in or near.

It reports findings for the generic DNSH boxes of the JNGT (January 2026, Boxes 4-3 to 4-7, printed
pp.18-20). It informs an answer and the bank's review; it never gives a pass or a fail.
Layers are files in a folder (env ISHARA_LAYERS_DIR, default app/data/layers). They are not in this
repository because their licences are not cleared. A missing layer is reported as "not loaded".
Where no file exists, a layer can be supplied privately as text: gzip then base64 of the file in the
variable ISHARA_LAYER_<NAME> (KBA, GW_BASINS, GW_VULNERABILITY, WHC), continued in <NAME>_2, _3 and so on.
  kba.json               Key Biodiversity Areas (Box 4-7 names KBAs)
  gw_basins.json         groundwater basins (context for Box 4-4)
  gw_vulnerability.json  groundwater vulnerability class on a grid (context for Boxes 4-4 and 4-5)
  whc.json               UNESCO World Heritage properties, one point each with a radius (Box 4-7 names them)
"Near" is not defined in Box 4-7. NEAR_KM is our draft method until ECO Consult sets it.
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import os
from functools import lru_cache
from pathlib import Path

NEAR_KM = 5.0   # draft: distance that counts as "near" a mapped area
GRID_KM = 5.0   # draft: the grid picture is 1 to 6 km off, so the worst class this close is also reported
REF = {"kba": "JNGT Box 4-7, printed p.20", "whc": "JNGT Box 4-7, printed p.20", "water": "JNGT Box 4-4, printed p.19", "pollution": "JNGT Box 4-5, printed pp.19-20"}


def _dir() -> Path:
    return Path(os.environ.get("ISHARA_LAYERS_DIR") or Path(__file__).parent / "data" / "layers")


@lru_cache(maxsize=8)
def _load(folder: str, name: str) -> dict | None:
    p = Path(folder) / name
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    key = "ISHARA_LAYER_" + name.removesuffix(".json").upper()
    text, n = os.environ.get(key, ""), 2
    while text and os.environ.get(f"{key}_{n}"):
        text, n = text + os.environ[f"{key}_{n}"], n + 1
    try:
        return json.loads(gzip.decompress(base64.b64decode(text)).decode("utf-8")) if text else None
    except Exception:
        return None


LAYERS = ("kba.json", "gw_basins.json", "gw_vulnerability.json", "whc.json")


def store(name: str, raw: bytes) -> dict:
    """Save one layer file sent by the operator into the layers folder. Checked to be a layer first."""
    if name not in LAYERS:
        raise ValueError("unknown layer")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or not ("features" in data or "rows" in data):
        raise ValueError("not a layer file")
    _dir().mkdir(parents=True, exist_ok=True)
    (_dir() / name).write_bytes(raw)
    _load.cache_clear()
    return {"saved": name, "bytes": len(raw), "loaded": [n for n in LAYERS if _layer(n)]}


def _layer(name: str) -> dict | None:
    return _load(str(_dir()), name)


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i], ring[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygon(lon: float, lat: float, rings: list) -> bool:
    """rings = outer ring then holes."""
    return bool(rings) and _in_ring(lon, lat, rings[0]) and not any(_in_ring(lon, lat, h) for h in rings[1:])


def _km_to_ring(lon: float, lat: float, ring: list) -> float:
    """Shortest distance in km from the point to the ring's edges (flat-earth, fine at these distances)."""
    kx, ky = 111.32 * math.cos(math.radians(lat)), 110.57
    best = float("inf")
    for i in range(len(ring) - 1):
        ax, ay = (ring[i][0] - lon) * kx, (ring[i][1] - lat) * ky
        bx, by = (ring[i + 1][0] - lon) * kx, (ring[i + 1][1] - lat) * ky
        dx, dy = bx - ax, by - ay
        t = 0.0 if not (dx or dy) else max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def _areas(layer: dict, lon: float, lat: float, near_km: float) -> tuple[list, list]:
    inside, near = [], []
    for f in layer["features"]:
        if any(_in_polygon(lon, lat, rings) for rings in f["polygons"]):
            inside.append(f["properties"])
            continue
        km = min((_km_to_ring(lon, lat, rings[0]) for rings in f["polygons"] if rings), default=float("inf"))
        if km <= near_km:
            near.append({**f["properties"], "km": round(km, 1)})
    return inside, sorted(near, key=lambda x: x["km"])


def _grid(layer: dict, lon: float, lat: float, radius_km: float) -> dict:
    step, rows = layer["step"], layer["rows"]
    j, i = int((layer["lat1"] - lat) / step), int((lon - layer["lon0"]) / step)
    if not (0 <= j < len(rows) and 0 <= i < len(rows[0])):
        return {"here": "0", "worst_nearby": "0"}
    n = max(1, round(radius_km / (step * 110.57)))
    near = [rows[y][x] for y in range(max(0, j - n), min(len(rows), j + n + 1))
            for x in range(max(0, i - n), min(len(rows[0]), i + n + 1))]
    return {"here": rows[j][i], "worst_nearby": max(near)}


def _km(lon: float, lat: float, point: list) -> float:
    kx, ky = 111.32 * math.cos(math.radians(lat)), 110.57
    return math.hypot((point[0] - lon) * kx, (point[1] - lat) * ky)


def _points(layer: dict, lon: float, lat: float, near_km: float) -> tuple[list, list]:
    """Sites given as a point and a radius (no boundary held): 'within' the radius, or 'near' within radius + near_km."""
    within, near = [], []
    for f in layer["features"]:
        km, r = _km(lon, lat, f["point"]), f["properties"].get("radius_km", 0)
        if km <= r:
            within.append({**f["properties"], "km": round(km, 1)})
        elif km <= r + near_km:
            near.append({**f["properties"], "km": round(km, 1)})
    return sorted(within, key=lambda x: x["km"]), sorted(near, key=lambda x: x["km"])


def _src(layer: dict) -> dict:
    return {k: layer.get(k) for k in ("title", "source_file", "licence", "method") if layer.get(k)}


def screen(lat: float, lon: float) -> dict:
    """Findings for one point. Every block says which layer it came from, or that the layer is not loaded."""
    out: dict = {"lat": lat, "lon": lon, "near_km": NEAR_KM, "findings": [],
                 "status": "Demo data. Layer licences are not cleared; findings are for review, not a result."}
    kba, basins, vul, whc = _layer("kba.json"), _layer("gw_basins.json"), _layer("gw_vulnerability.json"), _layer("whc.json")

    if basins:
        inside, _ = _areas(basins, lon, lat, 0)
        out["groundwater_basin"] = {"name": inside[0]["name"] if inside else None, "ref": REF["water"], "source": _src(basins)}
        out["in_mapped_area"] = bool(inside)
    else:
        out["groundwater_basin"] = {"loaded": False}

    if kba:
        inside, near = _areas(kba, lon, lat, NEAR_KM)
        out["biodiversity"] = {"inside": inside, "near": near, "ref": REF["kba"], "source": _src(kba)}
        if inside:
            out["findings"].append({"box": "4-7", "code": "kba_inside", "text": "Inside a Key Biodiversity Area: " + ", ".join(a["name"] for a in inside)})
        elif near:
            out["findings"].append({"box": "4-7", "code": "kba_near", "text": f"Within {NEAR_KM:g} km of a Key Biodiversity Area: " + ", ".join(f"{a['name']} ({a['km']} km)" for a in near)})
    else:
        out["biodiversity"] = {"loaded": False}

    if whc:
        within, near = _points(whc, lon, lat, NEAR_KM)
        out["heritage"] = {"within": within, "near": near, "ref": REF["whc"], "source": _src(whc),
                           "note": "Distances are to the site's listed point; boundaries are not held."}
        if within:
            out["findings"].append({"box": "4-7", "code": "whc_within", "text": "Within the area of a World Heritage site: " + ", ".join(f"{a['name']} ({a['km']} km from its point)" for a in within)})
        elif near:
            out["findings"].append({"box": "4-7", "code": "whc_near", "text": f"Within {NEAR_KM:g} km of a World Heritage site: " + ", ".join(f"{a['name']} ({a['km']} km from its point)" for a in near)})
    else:
        out["heritage"] = {"loaded": False}

    if vul and out.get("in_mapped_area", True):
        g, names = _grid(vul, lon, lat, GRID_KM), vul["classes"]
        out["groundwater_vulnerability"] = {"here": names[g["here"]], "worst_within_km": GRID_KM, "worst_nearby": names[g["worst_nearby"]],
                                            "ref": f"{REF['water']}; {REF['pollution']}", "source": _src(vul)}
        if g["worst_nearby"] in ("4", "5"):
            out["findings"].append({"box": "4-4, 4-5", "code": "gw_vulnerability_" + ("very_high" if g["worst_nearby"] == "5" else "high"),
                                    "text": f"Groundwater vulnerability mapped as {names[g['worst_nearby']]} within {GRID_KM:g} km"})
    elif vul:
        out["groundwater_vulnerability"] = {"here": "Not mapped", "worst_nearby": "Not mapped"}
    else:
        out["groundwater_vulnerability"] = {"loaded": False}
    return out
