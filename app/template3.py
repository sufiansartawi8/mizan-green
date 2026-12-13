"""CBJ Annex 2 Template 3 ("Green Finance Report") export.

What we know (from Suf's Annex 2 xlsx, via the prior-chat extraction; verify):
  Template 3 asks for taxonomy-aligned green credit facilities as
  (a) stock at period end and (b) semi-annual flow, each in thousand JD and as
  a share of total credit facilities; then wider green finance vs total assets.
  Filed half-yearly under CBJ Disclosure and Reporting Regulations No. 1 of 2026.

PROVISIONAL until cbj_annex2_seed.json is loaded:
  * exact row labels / cell positions of the official sheet
  * whether Amber counts as "taxonomy-aligned" (default: Green only)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .engine import load_activities
from .models import LoanRequest, RegisterRow, ScreeningResult, Verdict

ALIGNED_VERDICTS = {Verdict.green}  # Not found whether Amber counts; keep Green only

VERDICT_LABEL = {
    "green": "Green (aligned)",
    "amber": "Amber (transitional)",
    "red": "Red (not aligned)",
    "insufficient_information": "Insufficient information",
}


def half_year(d: date) -> tuple[date, date]:
    if d.month <= 6:
        return date(d.year, 1, 1), date(d.year, 6, 30)
    return date(d.year, 7, 1), date(d.year, 12, 31)


@dataclass
class Template3Figures:
    period_start: date
    period_end: date
    stock_jod: float
    flow_jod: float
    total_facilities_jod: float | None
    n_aligned: int
    n_screened: int

    @property
    def stock_kjod(self) -> float:
        return round(self.stock_jod / 1000, 1)

    @property
    def flow_kjod(self) -> float:
        return round(self.flow_jod / 1000, 1)

    def share(self, v: float) -> float | None:
        if not self.total_facilities_jod:
            return None
        return round(100 * v / self.total_facilities_jod, 2)


def register_row(loan: LoanRequest, res: ScreeningResult) -> RegisterRow:
    act = load_activities()[res.activity_id]
    return RegisterRow(
        bank_ref=loan.bank_ref,
        borrower_type=loan.borrower_type.value,
        cbj_sector=loan.cbj_sector or "",
        cbj_section=loan.cbj_section or "",
        jngt_sector=act.sector,
        activity=act.name,
        jngt_code=act.jngt_code,
        amount_jod=loan.amount_jod,
        outstanding_jod=loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod,
        granted_on=loan.granted_on.isoformat(),
        verdict=VERDICT_LABEL[res.verdict.value],
        rule_status="DRAFT rules" if res.uses_draft_rules else "Verified rules",
        screened_at=res.screened_at.strftime("%Y-%m-%d %H:%M"),
    )


def compute(pairs: list[tuple[LoanRequest, ScreeningResult]], period_end: date,
            total_facilities_jod: float | None = None) -> Template3Figures:
    start, end = half_year(period_end)
    stock = flow = 0.0
    n = 0
    for loan, res in pairs:
        if res.verdict not in ALIGNED_VERDICTS or loan.granted_on > end:
            continue
        n += 1
        stock += loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod
        if start <= loan.granted_on <= end:
            flow += loan.amount_jod
    return Template3Figures(start, end, stock, flow, total_facilities_jod, n, len(pairs))


def build_xlsx(pairs, period_end: date, total_facilities_jod: float | None = None) -> bytes:
    f = compute(pairs, period_end, total_facilities_jod)
    wb = Workbook()
    ws = wb.active
    ws.title = "Green Finance Report"
    red = Font(bold=True, color="B00020")
    ws.append(["CBJ Annex 2 - Template 3: Green Finance Report"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["PROVISIONAL LAYOUT: row labels to be matched to the official Annex 2 sheet. Rules are DRAFT until verified."])
    ws["A2"].font = red
    ws.append([f"Reporting period: {f.period_start} to {f.period_end}"])
    ws.append([])
    ws.append(["Item", "Thousand JD", "% of total credit facilities"])
    for c in ws[5]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F6F43")
    ws.append(["Taxonomy-aligned green credit facilities: stock (period end)", f.stock_kjod, f.share(f.stock_jod)])
    ws.append(["Taxonomy-aligned green credit facilities: flow (half-year)", f.flow_kjod, f.share(f.flow_jod)])
    ws.append(["Wider green finance vs total assets", "Not computed", "Not computed"])
    ws.append([])
    ws.append([f"Aligned facilities counted: {f.n_aligned} of {f.n_screened} screened. Aligned = Green only."])
    if not total_facilities_jod:
        ws.append(["Total credit facilities not entered: shares left blank."])
        ws.cell(ws.max_row, 1).font = red
    ws.column_dimensions["A"].width = 62
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 28

    reg = wb.create_sheet("Loan register")
    cols = list(RegisterRow.model_fields)
    reg.append(cols)
    for c in reg[1]:
        c.font = Font(bold=True)
    for loan, res in pairs:
        r = register_row(loan, res)
        reg.append([getattr(r, k) for k in cols])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
