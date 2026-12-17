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
