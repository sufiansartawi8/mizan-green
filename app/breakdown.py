"""Green and transition (Amber) lending by taxonomy sector and activity, and by governorate.

Only files whose documents are all checked count (Confirmed). Green and Amber are kept in
separate columns and never added together. Amounts: eligible share x balance at period end
(stock) and eligible share x amount granted in the half-year (granted).
"""
from __future__ import annotations

from datetime import date

from .engine import load_activities
from .template3 import eligible_share, half_year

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
    total, govs = _zero(), {}
    for loan, res, meta in files:
        v = res.verdict.value
        if v not in ("green", "amber") or loan.granted_on > end:
            continue
        if state_of(loan, res, meta).status != "confirmed":
            continue
        hit = index.get(GUIDED_TO_CATALOGUE.get(res.activity_id or "", res.activity_id or ""))
        if not hit:
            continue
        share = eligible_share(loan)
        stock = share * (loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod)
        new = share * loan.amount_jod if start <= loan.granted_on <= end else 0.0
        gov = govs.setdefault(loan.governorate or "Not recorded", _zero())
        for bucket in (hit[1], hit[0]["total"], total, gov):
            bucket[f"{v}_stock"] += stock
            bucket[f"{v}_new"] += new
            bucket["n"] += 1
    return {"sectors": sectors, "total": total, "period_start": start, "period_end": end,
            "governorates": sorted(govs.items(), key=lambda kv: -(kv[1]["green_stock"] + kv[1]["amber_stock"]))}
