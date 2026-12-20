"""CBJ Annex 2 Template 3 ("Green Finance Report") export.

Source: CBJ Annex 2 xlsx, sheet 'Green Finance Report ', rows 3-17:
  Template 3 asks for taxonomy-aligned green credit facilities as
  (a) stock at period end and (b) semi-annual flow, each in thousand JD and as
  a share of total credit facilities; then wider green finance vs total assets.
  Filed half-yearly under CBJ Disclosure and Reporting Regulations No. 1 of 2026.

Layout: filled into the official CBJ Annex 2 workbook (app/data/cbj_annex2_template.xlsx).
A facility can be split into lines; only its Green lines count (JNGT FAQs v8 Q3.6, p.8).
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
    "insufficient_information": "Requiring further evidence",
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
    # Section 2 (rows 11-12): other green instruments entered by hand, and total assets
    other_stock_jod: float = 0.0
    other_flow_jod: float = 0.0
    total_assets_jod: float | None = None
    n_other: int = 0

    @property
    def gf_stock_jod(self) -> float:
        """Row 11: direct green facilities plus other green instruments (Annex 2 Template 3, note in A17)."""
        return self.stock_jod + self.other_stock_jod

    @property
    def gf_flow_jod(self) -> float:
        return self.flow_jod + self.other_flow_jod

    def asset_share(self, v: float) -> float | None:
        if not self.total_assets_jod:
            return None
        return round(100 * v / self.total_assets_jod, 2)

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


@dataclass
class Part:
    """One line of a facility: what it finances, how much, and its taxonomy result."""
    label: str
    activity_id: str | None
    activity_name: str
    jngt_code: str
    amount_jod: float
    verdict: str
    lead: bool = False


def parts(loan: LoanRequest, res: ScreeningResult) -> list[Part]:
    """The facility line by line. Amounts always add up to the loan amount.

    Split facility: the first line is the loan's own activity with what is left after the
    further lines. Older mixed loans (one eligible amount): the green part, then the rest.
    Basis: part of a financing can be aligned (JNGT FAQs v8 Q3.6, p.8).
    """
    first = dict(label=loan.purpose or res.activity_name, activity_id=res.activity_id,
                 activity_name=res.activity_name, jngt_code=res.jngt_code, verdict=res.verdict.value, lead=True)
    if res.lines:
        rest = max(loan.amount_jod - sum(r.amount_jod or 0 for r in res.lines), 0.0)
        return [Part(amount_jod=rest, **first)] + [
            Part(r.line_label or r.activity_name, r.activity_id, r.activity_name, r.jngt_code,
                 r.amount_jod or 0.0, r.verdict.value) for r in res.lines]
    green = loan.amount_jod if loan.eligible_amount_jod is None else min(loan.eligible_amount_jod, loan.amount_jod)
    out = [Part(amount_jod=green, **first)]
    if green < loan.amount_jod:
        out.append(Part("Rest of the loan", None, "Out of scope", "-", loan.amount_jod - green, "out_of_scope"))
    return out


def aligned_amount(loan: LoanRequest, res: ScreeningResult, verdict: str = "green") -> float:
    return sum(p.amount_jod for p in parts(loan, res) if p.verdict == verdict)


def eligible_share(loan: LoanRequest, res: ScreeningResult | None = None) -> float:
    """Share of the loan on Green lines. Without a result: the declared eligible share."""
    if not loan.amount_jod:
        return 0.0
    if res is None:
        if loan.eligible_amount_jod is None:
            return 1.0
        return min(loan.eligible_amount_jod / loan.amount_jod, 1.0)
    return min(aligned_amount(loan, res) / loan.amount_jod, 1.0)


def register_rows(loan: LoanRequest, res: ScreeningResult) -> list[RegisterRow]:
    """One register row per line of the facility."""
    acts = load_activities()
    out = loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod
    rows = []
    for i, p in enumerate(parts(loan, res), 1):
        act = acts.get(p.activity_id or "")
        rows.append(RegisterRow(
            bank_ref=loan.bank_ref,
            line=f"{i}. {p.label}",
            borrower_type=loan.borrower_type.value,
            cbj_sector=loan.cbj_sector or "",
            cbj_section=loan.cbj_section or "",
            jngt_sector=act.sector if act else "-",
            activity=act.name if act else p.activity_name,
            jngt_code=act.jngt_code if act else "-",
            eligible_amount_jod=round(p.amount_jod if p.verdict == "green" else 0.0, 2),
            amount_jod=round(p.amount_jod, 2),
            outstanding_jod=round(out * p.amount_jod / loan.amount_jod, 2),
            granted_on=loan.granted_on.isoformat(),
            verdict=VERDICT_LABEL[p.verdict],
            rule_status="DRAFT rules" if res.uses_draft_rules else "Verified rules",
            screened_at=res.screened_at.strftime("%Y-%m-%d %H:%M"),
        ))
    return rows


def register_row(loan: LoanRequest, res: ScreeningResult) -> RegisterRow:
    return register_rows(loan, res)[0]


def compute(pairs: list[tuple[LoanRequest, ScreeningResult]], period_end: date,
            total_facilities_jod: float | None = None, confirmed: set[int] | None = None,
            other: "OtherGreen | None" = None) -> Template3Figures:
    """confirmed: ids of loans whose evidence is complete and signed off. None = count every Green line.

    Only Green lines count, line by line (JNGT FAQs v8 Q3.6, p.8). Green lines still missing
    proof or the second sign-off are reported separately and not claimed as aligned:
    "requiring further evidence" (JNGT FAQs v8 Q3.8, p.9).
    """
    start, end = half_year(period_end)
    stock = flow = pending = 0.0
    n = n_pending = 0
    for loan, res in pairs:
        share = eligible_share(loan, res)
        if not share or loan.granted_on > end:
            continue
        if confirmed is not None and loan.id not in confirmed:
            n_pending += 1
            pending += share * loan.amount_jod
            continue
        n += 1
        stock += share * (loan.outstanding_jod if loan.outstanding_jod is not None else loan.amount_jod)
        if start <= loan.granted_on <= end:
            flow += share * loan.amount_jod
    f = Template3Figures(start, end, stock, flow, total_facilities_jod, n, len(pairs), pending, n_pending)
    if other:
        f.other_stock_jod, f.other_flow_jod = other.stock_jod, other.flow_jod
        f.total_assets_jod, f.n_other = other.total_assets_jod, other.n
    return f


@dataclass
class OtherGreen:
    """Section 2 inputs the tool cannot derive from lending: entered by hand by the bank.

    Annex 2 Template 3, note under the table (cell A17): green finance "is not limited solely
    to lending activities but also encompasses, in addition to direct green credit facilities,
    ... green shares, green bonds, green sukuk, etc."
    """
    stock_jod: float = 0.0
    flow_jod: float = 0.0
    total_assets_jod: float | None = None
    n: int = 0


ANNEX2_PATH = Path(__file__).parent / "data" / "cbj_annex2_template.xlsx"
T3_SHEET = "Green Finance Report "   # trailing space as in the CBJ file


def build_xlsx(pairs, period_end: date, total_facilities_jod: float | None = None,
               bank_name: str | None = None, confirmed: set[int] | None = None,
               other: OtherGreen | None = None, brand: str = "Ishara",
               stock_jod: float | None = None, flow_jod: float | None = None) -> bytes:
    """Fill the official CBJ Annex 2 workbook, sheet 'Green Finance Report ' (Template 3).

    Cells (Annex 2 xlsx, Template 3 sheet):
      B5/C5  direct green credit facilities, stock: thousand JD / % of total facilities
      B6/C6  same, semi-annual flow
      B11/C11, B12/C12 total green finance (direct facilities plus green shares, bonds,
             sukuk: note in A17) vs total assets. Filled only when the bank has entered its
             other green instruments (other is not None); otherwise left blank.
    Introduction sheet: C15 bank name, C20 report date.
    """
    f = compute(pairs, period_end, total_facilities_jod, confirmed, other)
    if stock_jod is not None:      # the bank typed its own figure (manual fill)
        f.stock_jod = stock_jod
    if flow_jod is not None:
        f.flow_jod = flow_jod
    wb = load_workbook(ANNEX2_PATH)
    ws = wb[T3_SHEET]
    ws["B5"] = f.stock_kjod
    ws["B6"] = f.flow_kjod
    if total_facilities_jod:
        ws["C5"] = f.share(f.stock_jod) / 100
        ws["C6"] = f.share(f.flow_jod) / 100
        ws["C5"].number_format = ws["C6"].number_format = "0.00%"
    if other is not None:
        ws["B11"] = round(f.gf_stock_jod / 1000, 1)
        ws["B12"] = round(f.gf_flow_jod / 1000, 1)
        if f.total_assets_jod:
            ws["C11"] = f.asset_share(f.gf_stock_jod) / 100
            ws["C12"] = f.asset_share(f.gf_flow_jod) / 100
            ws["C11"].number_format = ws["C12"].number_format = "0.00%"
        rows_note = (f"Rows 11-12 = rows 5-6 plus {f.n_other} other green instruments entered by the bank "
                     "(declared by the bank, not screened by the tool).")
    else:
        rows_note = "Rows 11-12 not filled: the bank has not entered its other green instruments."
    ws["A14"] = (f"Prepared by {brand} (demo, DRAFT rules). Period {f.period_start} to {f.period_end}. "
                 f"{f.n_aligned} of {f.n_screened} screened facilities carry aligned lines (Confirmed Green, "
                 f"signed off by a second person; {f.n_pending} Green awaiting evidence or sign-off not counted, "
                 f"JNGT FAQs Q3.8). {rows_note}")
    ws["A14"].font = Font(italic=True, color="B00020")
    intro = wb["Introduction"]
    if bank_name:
        intro["C15"] = bank_name
    intro["C20"] = f.period_end.isoformat()

    reg = wb.create_sheet("Loan register")
    cols = list(RegisterRow.model_fields)
    reg.append(cols)
    for c in reg[1]:
        c.font = Font(bold=True)
    for loan, res in pairs:
        for r in register_rows(loan, res):
            reg.append([getattr(r, k) for k in cols])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
