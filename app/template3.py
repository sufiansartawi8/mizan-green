"""CBJ Annex 2 Template 3 ("Green Finance Report") export.

Source: CBJ Annex 2 xlsx, sheet 'Green Finance Report ', rows 3-17:
  Template 3 asks for taxonomy-aligned green credit facilities as
  (a) stock at period end and (b) semi-annual flow, each in thousand JD and as
  a share of total credit facilities; then wider green finance vs total assets.
  Filed half-yearly under CBJ Disclosure and Reporting Regulations No. 1 of 2026.

Layout: filled into the official CBJ Annex 2 workbook (app/data/cbj_annex2_template.xlsx).
Open: whether Amber counts as "taxonomy-aligned" (default: Green only) - Not found.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from io import BytesIO

from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font

from .engine import load_activities
from .models import LoanRequest, RegisterRow, ScreeningResult, Verdict

ALIGNED_VERDICTS = {Verdict.green}  # Not found whether Amber counts; keep Green only

VERDICT_LABEL = {
    "green": "Green (aligned)",
    "amber": "Amber (transitional)",
    "red": "Red (not aligned)",
    "out_of_scope": "Out of scope",
    "insufficient_information": "Unknown (information pending)",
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
    pending_jod: float = 0.0   # Green but still "requiring further evidence" (JNGT FAQs Q3.8 p.9): not counted
    n_pending: int = 0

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


def eligible_share(loan: LoanRequest) -> float:
    if loan.eligible_amount_jod is None or not loan.amount_jod:
        return 1.0
    return min(loan.eligible_amount_jod / loan.amount_jod, 1.0)


def register_row(loan: LoanRequest, res: ScreeningResult) -> RegisterRow:
    act = load_activities().get(res.activity_id or "")
    return RegisterRow(
        bank_ref=loan.bank_ref,
        borrower_type=loan.borrower_type.value,
        cbj_sector=loan.cbj_sector or "",
        cbj_section=loan.cbj_section or "",
        jngt_sector=act.sector if act else "-",
        activity=act.name if act else res.activity_name,
        jngt_code=act.jngt_code if act else "-",
        eligible_amount_jod=round(loan.amount_jod * eligible_share(loan), 2),
        amount_jod=loan.amount_jod,
        outstanding_jod=loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod,
        granted_on=loan.granted_on.isoformat(),
        verdict=VERDICT_LABEL[res.verdict.value],
        rule_status="DRAFT rules" if res.uses_draft_rules else "Verified rules",
        screened_at=res.screened_at.strftime("%Y-%m-%d %H:%M"),
    )


def compute(pairs: list[tuple[LoanRequest, ScreeningResult]], period_end: date,
            total_facilities_jod: float | None = None, confirmed: set[int] | None = None) -> Template3Figures:
    """confirmed: ids of loans whose evidence is complete. None = count every Green loan.

    With it, Green loans still missing proof are reported separately and not claimed as
    aligned: "requiring further evidence" (JNGT FAQs v8 Q3.8, p.9).
    """
    start, end = half_year(period_end)
    stock = flow = pending = 0.0
    n = n_pending = 0
    for loan, res in pairs:
        if res.verdict not in ALIGNED_VERDICTS or loan.granted_on > end:
            continue
        if confirmed is not None and loan.id not in confirmed:
            n_pending += 1
            pending += eligible_share(loan) * loan.amount_jod
            continue
        n += 1
        share = eligible_share(loan)
        stock += share * (loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod)
        if start <= loan.granted_on <= end:
            flow += share * loan.amount_jod
    return Template3Figures(start, end, stock, flow, total_facilities_jod, n, len(pairs), pending, n_pending)


ANNEX2_PATH = Path(__file__).parent / "data" / "cbj_annex2_template.xlsx"
T3_SHEET = "Green Finance Report "   # trailing space as in the CBJ file


def build_xlsx(pairs, period_end: date, total_facilities_jod: float | None = None,
               bank_name: str | None = None, confirmed: set[int] | None = None) -> bytes:
    """Fill the official CBJ Annex 2 workbook, sheet 'Green Finance Report ' (Template 3).

    Cells (Annex 2 xlsx, Template 3 sheet):
      B5/C5  direct green credit facilities, stock: thousand JD / % of total facilities
      B6/C6  same, semi-annual flow
      B11/C11, B12/C12 green finance incl. bonds/sukuk/shares vs total assets:
             left blank: needs non-lending data the tool does not hold.
    Introduction sheet: C15 bank name, C20 report date.
    """
    f = compute(pairs, period_end, total_facilities_jod, confirmed)
    wb = load_workbook(ANNEX2_PATH)
    ws = wb[T3_SHEET]
    ws["B5"] = f.stock_kjod
    ws["B6"] = f.flow_kjod
    if total_facilities_jod:
        ws["C5"] = f.share(f.stock_jod) / 100
        ws["C6"] = f.share(f.flow_jod) / 100
        ws["C5"].number_format = ws["C6"].number_format = "0.00%"
    ws["A14"] = (f"Prepared by Mizan Green (demo, DRAFT rules). Period {f.period_start} to {f.period_end}. "
                 f"{f.n_aligned} of {f.n_screened} screened facilities aligned (Confirmed Green only; "
                 f"{f.n_pending} Green awaiting evidence not counted, JNGT FAQs Q3.8). "
                 "Rows 11-12 not filled: need non-lending green finance data.")
    ws["A14"].font = Font(italic=True, color="B00020")
    intro = wb["Introduction"]
    if bank_name:
        intro["C15"] = bank_name
    intro["C20"] = f.period_end.isoformat()

    reg = wb.create_sheet("Mizan loan register")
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
