"""Free tools that pre-fill the location checks of DNSH. They inform an answer; they never give it.

Climate hazards: ThinkHazard! (GFDRR, World Bank), named for the exposure step in the official JNGT
FAQs how-to box (pp.13-14). Classified hazard levels are CC BY. Looked up live per governorate; when
the service does not answer, the snapshot in data/thinkhazard.json is used and dated.
Protected areas: the reserves listed by RSCN (JNGT Box 4-7, printed p.20 names RSCN reserves, UNESCO
sites, Key Biodiversity Areas and marine areas). A list of names, not a boundary check.
Water, pollution, circular economy and legal compliance have no tool: they stay declarations.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import date
from pathlib import Path

_D = Path(__file__).parent / "data"
TH = json.loads((_D / "thinkhazard.json").read_text(encoding="utf-8"))
PA = json.loads((_D / "protected_areas.json").read_text(encoding="utf-8"))
LEVELS = {"HIG": "High", "MED": "Medium", "LOW": "Low", "VLO": "Very low", "no-data": "No data"}
ORDER = ["HIG", "MED", "LOW", "VLO", "no-data"]
TH_SOURCE = "ThinkHazard! (GFDRR, World Bank), classified hazard levels, CC BY"
TH_REF = "Official JNGT FAQs how-to box, pp.13-14; JNGT Box 4-3, printed pp.18-19"
PA_REF = "JNGT Box 4-7, printed p.20"
# Questions each tool informs (rule-file input keys).
HAZARD_FIELDS = {"climate_risk_screen"}
AREA_FIELDS = {"sensitive_area", "site_ok"}
_cache: dict[str, tuple[float, dict | None]] = {}


def _live(code: str) -> dict | None:
    """Levels from the ThinkHazard report API, or None. Cached for six hours, failures for ten minutes."""
    if os.environ.get("ISHARA_LIVE_TOOLS", "1") != "1":
        return None
    hit = _cache.get(code)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        req = urllib.request.Request(f"https://thinkhazard.org/en/report/{code}.json", headers={"User-Agent": "green-loan-screening"})
        with urllib.request.urlopen(req, timeout=3) as r:
            rows = json.loads(r.read().decode("utf-8"))
        got = {x["hazardtype"]["mnemonic"]: x["hazardlevel"]["mnemonic"] for x in rows}
        got = got if got and set(got.values()) <= set(LEVELS) else None
    except Exception:
        got = None
    _cache[code] = (time.time() + (6 * 3600 if got else 600), got)
    return got


def hazard_screen(governorate: str | None) -> dict | None:
    """ThinkHazard levels for the governorate, highest first. None when no governorate was given."""
    g = TH["governorates"].get(governorate or "")
    if not g:
        return None
    live = _live(g["code"])
    levels = live or g["levels"]
    rows = sorted(({"code": k, "name": TH["hazards"].get(k, k), "level": v, "title": LEVELS[v]} for k, v in levels.items()),
                  key=lambda x: ORDER.index(x["level"]))
    return {"governorate": governorate, "url": g["url"], "rows": rows, "live": bool(live),
            "retrieved": date.today().isoformat() if live else TH["retrieved"],
            "flagged": [x for x in rows if x["level"] in ("HIG", "MED")], "source": TH_SOURCE, "ref": TH_REF}


def protected_areas(governorate: str | None) -> dict:
    """Listed reserves: those the source places in this governorate, and those it gives no governorate for."""
    here = [a["name"] for a in PA["areas"] if governorate and a["governorate"] == governorate]
    unplaced = [a["name"] for a in PA["areas"] if not a["governorate"]]
    return {"governorate": governorate, "here": here, "unplaced": unplaced, "source": PA["source"],
            "retrieved": PA["retrieved"], "ref": PA_REF}


# ---- Ground slope at the map pin, from open elevation tiles (Terrarium encoding, about 30 m a pixel at zoom 12). ----
# A screening figure only: it says how steep the ground is at the pin, not whether a slope is stable.
ELEV_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ELEV_SOURCE = "Open elevation tiles (Terrarium, Mapzen/AWS Open Data), about 30 m grid"
_SLOPE_CACHE: dict = {}


def _png_rgb(data: bytes) -> list[list[tuple[int, int, int]]]:
    """Decode an 8-bit RGB or RGBA PNG without extra libraries."""
    import struct
    import zlib
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, w = 8, b"", 0
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            if depth != 8 or ctype not in (2, 6):
                raise ValueError("unsupported PNG")
            bpp = 3 if ctype == 2 else 4
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    raw, stride, rows, prev = zlib.decompress(idat), w * bpp, [], bytearray(w * bpp)
    for r in range(h):
        f, line = raw[r * (stride + 1)], bytearray(raw[r * (stride + 1) + 1:(r + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([(line[i], line[i + 1], line[i + 2]) for i in range(0, stride, bpp)])
        prev = line
    return rows


def slope_at(lat: float, lon: float, z: int = 12) -> dict | None:
    """-> {"deg", "pct", "elev_m", "source"} for the pin, or None when the lookup is off or fails."""
    import math
    if os.environ.get("ISHARA_LIVE_TOOLS", "1") != "1":
        return None
    key = (round(lat, 4), round(lon, 4))
    if key in _SLOPE_CACHE:
        return _SLOPE_CACHE[key]
    try:
        n = 2 ** z
        fx = (lon + 180) / 360 * n
        fy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
        tx, ty = int(fx), int(fy)
        req = urllib.request.Request(ELEV_URL.format(z=z, x=tx, y=ty), headers={"User-Agent": "green-loan-screening/1.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            px = _png_rgb(r.read())
        size = len(px)
        cx = min(max(int((fx - tx) * size), 1), size - 2)
        cy = min(max(int((fy - ty) * size), 1), size - 2)
        e = [[px[cy + j][cx + i][0] * 256 + px[cy + j][cx + i][1] + px[cy + j][cx + i][2] / 256 - 32768 for i in (-1, 0, 1)] for j in (-1, 0, 1)]
        cell = 156543.03 * math.cos(math.radians(lat)) / n * (256 / size)
        dzdx = ((e[0][2] + 2 * e[1][2] + e[2][2]) - (e[0][0] + 2 * e[1][0] + e[2][0])) / (8 * cell)
        dzdy = ((e[2][0] + 2 * e[2][1] + e[2][2]) - (e[0][0] + 2 * e[0][1] + e[0][2])) / (8 * cell)
        rise = math.hypot(dzdx, dzdy)
        out = {"deg": round(math.degrees(math.atan(rise))), "pct": round(rise * 100), "elev_m": round(e[1][1]), "source": ELEV_SOURCE}
    except Exception:
        out = None
    _SLOPE_CACHE[key] = out
    return out
