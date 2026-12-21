"""Green and transition (Amber) lending by taxonomy sector and activity, and by governorate.

Only files whose documents are all checked and signed off by a second person count (Confirmed). Green and Amber are kept in
separate columns and never added together. Amounts: eligible share x balance at period end
(stock) and eligible share x amount granted in the half-year (granted).
"""
from __future__ import annotations

from datetime import date

from . import cbj
from .engine import load_activities
from .template3 import half_year, parts

# Guided activities report under the matching catalogue activity.
GUIDED_TO_CATALOGUE = {
    "energy.solar_pv": "cat.energy.a1",
    "construction.building_retrofit": "cat.construction.a3",
    "construction.ee_equipment": "cat.construction.a4",
    "construction.new_buildings": "cat.construction.a1",
    "transport.passenger_vehicles": "cat.transport.a1",
    "transport.road_freight": "cat.transport.a3",
}
SECTOR_ORDER = ["agriculture", "manufacturing", "energy", "water_waste", "transport", "tourism",
                "construction", "ict", "mining"]
COLS = ("green_stock", "green_new", "amber_stock", "amber_new")


def _zero() -> dict:
    return {c: 0.0 for c in COLS} | {"n": 0}


def compute(files, state_of, period_end: date) -> dict:
    """files: (loan, res, meta); state_of(loan, res, meta) -> FileState."""
    start, end = half_year(period_end)
    acts = load_activities()
    sectors = []
    index = {}
    for key in SECTOR_ORDER:
        rows = sorted((a for a in acts.values() if a.id.startswith(f"cat.{key}.a")),
                      key=lambda a: int(a.id.rsplit(".a", 1)[1]))
        if not rows:
            continue
        sec = {"key": key, "name": rows[0].sector, "rows": [], "total": _zero()}
        for a in rows:
            row = {"act": a, "no": int(a.id.rsplit(".a", 1)[1]), **_zero()}
            sec["rows"].append(row)
            index[a.id] = (sec, row)
        sectors.append(sec)
    total, govs, cbj_secs, dists = _zero(), {}, {}, {}
    for loan, res, meta in files:
        if loan.granted_on > end or state_of(loan, res, meta).status != "confirmed":
            continue
        out = loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod
        for part in parts(loan, res):                    # a split facility reports line by line
            v = part.verdict
            hit = index.get(GUIDED_TO_CATALOGUE.get(part.activity_id or "", part.activity_id or ""))
            if v not in ("green", "amber") or not hit:
                continue
            share = part.amount_jod / loan.amount_jod
            stock = share * out
            new = part.amount_jod if start <= loan.granted_on <= end else 0.0
            gov = govs.setdefault(loan.governorate or "Not recorded", _zero())
            # CBJ's own categories (Annex 2): the sector the loan reports under, and its sub-district
            placed = loan.cbj_sector or cbj.sector_for(loan.borrower_type.value, loan.activity_id, None)
            csec = cbj_secs.setdefault(placed or "Not recorded", _zero())
            csub = csec.setdefault("sections", {}).setdefault(loan.cbj_section or "Not recorded", _zero())
            dist = dists.setdefault((loan.governorate or "Not recorded", (meta or {}).get("district") or "Not recorded"), _zero())
            for bucket in (hit[1], hit[0]["total"], total, gov, csec, csub, dist):
                bucket[f"{v}_stock"] += stock
                bucket[f"{v}_new"] += new
                bucket["n"] += 1
    return {"sectors": sectors, "total": total, "period_start": start, "period_end": end,
            "governorates": sorted(govs.items(), key=lambda kv: -(kv[1]["green_stock"] + kv[1]["amber_stock"])),
            "cbj_sectors": [(k, {**v, "sections": sorted(v.get("sections", {}).items(), key=lambda kv: -(kv[1]["green_stock"] + kv[1]["amber_stock"]))})
                            for k, v in sorted(cbj_secs.items(), key=lambda kv: -(kv[1]["green_stock"] + kv[1]["amber_stock"]))],
            "districts": sorted(dists.items(), key=lambda kv: -(kv[1]["green_stock"] + kv[1]["amber_stock"]))}
