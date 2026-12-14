"""Green and transition (Amber) lending by taxonomy sector and activity, and by governorate.

Only files whose documents are all checked count (Confirmed). Green and Amber are kept in
separate columns and never added together. Amounts: eligible share x balance at period end
(stock) and eligible share x amount granted in the half-year (granted).
"""
from __future__ import annotations

from datetime import date
from io import BytesIO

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


def build_xlsx(b: dict, bank_name: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    ws = wb.active
    ws.title = "By activity"
    bold = Font(bold=True)
    ws["A1"], ws["A2"] = "Green and transition loans by taxonomy activity", bank_name
    ws["A1"].font = Font(bold=True, size=13)
    ws["A3"], ws["B3"], ws["C3"] = "Data as at end of period:", b["period_end"].isoformat(), "JOD thousands"
    ws.append([])
    ws.append(["", "Sector / activity (Jordan National Green Taxonomy)", "Green loans", "", "Transition (Amber) loans", ""])
    ws.append(["", "", "Outstanding at end of period", "Granted during the period",
               "Outstanding at end of period", "Granted during the period"])
    ws.merge_cells("C5:D5"); ws.merge_cells("E5:F5")
    for c in ws[5] + ws[6]:
        c.font = bold
        c.alignment = Alignment(wrap_text=True, vertical="top")
    k = lambda x: round(x / 1000, 1)
    for i, sec in enumerate(b["sectors"], 1):
        ws.append([i, sec["name"]])
        ws.cell(ws.max_row, 2).font = bold
        for r in sec["rows"]:
            ws.append([f"Activity {r['no']}", r["act"].name] + [k(r[c]) for c in COLS])
        ws.append(["Sector total", ""] + [k(sec["total"][c]) for c in COLS])
        for c in ws[ws.max_row]:
            c.font = bold
    ws.append(["Grand total", ""] + [k(b["total"][c]) for c in COLS])
    for c in ws[ws.max_row]:
        c.font = bold
    ws.append([])
    ws.append(["", "Counts only loans whose documents are all checked. Green and Amber are not added together."])
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 70
    for col in "CDEF":
        ws.column_dimensions[col].width = 20
    g = wb.create_sheet("By governorate")
    g.append(["Governorate", "Loans", "Green outstanding", "Green granted", "Amber outstanding", "Amber granted"])
    for c in g[1]:
        c.font = bold
    for name, v in b["governorates"]:
        g.append([name, v["n"]] + [k(v[c]) for c in COLS])
    g.column_dimensions["A"].width = 28
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
