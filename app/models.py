"""Data model for Ishara.

Three layers:
  1. Taxonomy data  - Activity -> Criterion (rule). Every item carries a
     source_ref (JNGT clause/page) and a status: "draft" until a human
     verifies it against the official PDF.
  2. Loan data      - LoanRequest with activity-specific answers.
  3. Output         - ScreeningResult per loan, RegisterRow per loan, aggregated into the
     CBJ Annex 2 Template 3 export.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class RuleStatus(str, Enum):
    draft = "draft"          # encoded from secondary reading, NOT verified
    verified = "verified"    # checked against JNGT PDF by a named person


class Operator(str, Enum):
    eq = "eq"
    ne = "ne"
    gte = "gte"
    lte = "lte"
    gt = "gt"
    lt = "lt"
    in_ = "in"
    not_in = "not_in"
    is_true = "is_true"
    is_false = "is_false"
    # Threshold not yet found in JNGT: always fails, so the criterion's on_fail
    # decides the cap (e.g. Amber until the Green threshold is verified).
    threshold_not_found = "threshold_not_found"


class Verification(BaseModel):
    status: RuleStatus = RuleStatus.draft
    verified_by: Optional[str] = None
    verified_on: Optional[date] = None
    note: Optional[str] = None


class InputField(BaseModel):
    """A question the credit officer answers for this activity."""
    key: str
    label: str
    label_ar: Optional[str] = None
    type: Literal["number", "boolean", "select", "text"]
    unit: Optional[str] = None
    options: Optional[list[str]] = None
    required: bool = True
    help: Optional[str] = None


class Criterion(BaseModel):
    """One machine-checkable taxonomy condition."""
    id: str
    field: str
    operator: Operator
    value: Any = None
    kind: Literal["eligibility", "technical", "dnsh", "mss", "exclusion", "evidence"]
    # what failing this criterion means: red (not aligned) or amber (transitional)
    on_fail: Literal["red", "amber", "unknown"] = "red"
    # "jngt" = taken from taxonomy text; "faq" = official CBJ JNGT FAQs; "eco" = legacy value, no longer used
    # loans where JNGT gives no simplified method. Must be disclosed as such.
    basis: Literal["jngt", "eco", "faq"] = "jngt"
    description: str
    fail_message: str
    source_ref: str = "Not found"   # JNGT clause / article / page
    verification: Verification = Field(default_factory=Verification)


class Activity(BaseModel):
    id: str                          # internal id, e.g. "energy.solar_pv"
    tier: Literal["guided", "catalogue"] = "guided"
    # catalogue entries quote the JNGT metric text for the officer
    criteria_text: Optional[dict[str, Optional[str]]] = None
    amber_sunset_year: Optional[int] = None   # last year the Amber route is open (engine.screen enforces it)
    amber_sunset_ref: Optional[str] = None
    jngt_code: str = "Not found"     # activity code as printed in JNGT
    sector: str
    name: str
    name_ar: Optional[str] = None
    objective: str = "Climate change mitigation"
    description: str
    source_ref: str = "Not found"
    verification: Verification = Field(default_factory=Verification)
    inputs: list[InputField]
    criteria: list[Criterion]
    required_documents: list[str] = []


class BorrowerType(str, Enum):
    corporate = "corporate"
    sme = "sme"
    individual = "individual"


class LoanLine(BaseModel):
    """One further part of a facility: its own purpose, amount and taxonomy result.

    Part of a financing can be aligned when the part, its proportion and the basis are
    stated (JNGT FAQs v8 Q3.6, p.8). The first line is the loan itself; its amount is
    what is left after the lines here.
    """
    label: str
    amount_jod: float = Field(gt=0)
    purpose_type: str = "asset"          # asset | general
    activity_id: Optional[str] = None
    answers: dict[str, Any] = {}


class LoanRequest(BaseModel):
    id: Optional[int] = None
    bank_ref: str
    borrower_name: str
    borrower_type: BorrowerType
    activity_id: Optional[str] = None    # None when triaged out of scope / unknown
    purpose_type: str = "asset"          # asset | general | unknown (triage)
    eligible_amount_jod: Optional[float] = Field(default=None, ge=0)  # green share of a mixed loan; default = amount
    cbj_sector: Optional[str] = None     # CBJ Annex 2 Template 1 sector
    cbj_section: Optional[str] = None    # CBJ Annex 2 Template 1 section
    governorate: Optional[str] = None
    amount_jod: float = Field(gt=0)
    outstanding_jod: Optional[float] = None   # for stock; defaults to amount
    granted_on: date = Field(default_factory=date.today)  # for semi-annual flow
    tenor_months: Optional[int] = None
    purpose: Optional[str] = None
    answers: dict[str, Any] = {}
    lines: list[LoanLine] = []           # further lines of a split facility (bank side)
    # What identifies the financed asset: chassis number (VIN), meter number, plot number or
    # quotation number. Used only to spot the same asset financed twice (app/duplicates.py).
    asset_id: Optional[str] = Field(default=None, max_length=60)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Verdict(str, Enum):
    """JNGT traffic-light outcome (Green / Amber / Red), plus a data gap state."""
    green = "green"                  # aligned
    amber = "amber"                  # transitional, e.g. retrofits >=20% (JNGT pp.124-125, draft)
    red = "red"                      # not aligned
    out_of_scope = "out_of_scope"    # activity not in JNGT (Table 3-2, printed p.16): not harmful, not green
    insufficient = "insufficient_information"   # shown as "Requiring further evidence" (JNGT FAQs 3.8, p.9)


class CriterionResult(BaseModel):
    criterion_id: str
    field: Optional[str] = None      # the question this criterion reads
    kind: str
    description: str
    passed: Optional[bool]           # None = answer missing
    message: str
    source_ref: str
    basis: str
    status: RuleStatus


class ScreeningResult(BaseModel):
    loan_id: Optional[int] = None
    activity_id: Optional[str] = None
    activity_name: str
    jngt_code: str
    verdict: Verdict
    results: list[CriterionResult]
    uses_draft_rules: bool
    missing_fields: list[str] = []
    borrower_type: Optional[str] = None
    # Three separate results. Aligned needs all three (JNGT FAQs v8 Q1.4, p.2).
    eligibility: Optional[str] = None    # asset: green | amber | red | unknown | out_of_scope
    dnsh: Optional[str] = None           # asset: yes | no | open | na
    safeguards: Optional[str] = None     # company: yes | no | open | na (individuals, households)
    # Green credit score 0-100 (T&C 1.1 objective 1). None if information is missing.
    green_score: Optional[int] = None
    score_breakdown: list[dict] = []
    # Split facility: every line's score weighted by its amount. None while any line is unanswered.
    facility_score: Optional[int] = None
    # Amber result only: the last year the Amber route is open for this activity (sunset date).
    amber_until: Optional[int] = None
    # Split facility: one result per further line, with that line's label and amount.
    lines: list["ScreeningResult"] = []
    line_label: Optional[str] = None
    amount_jod: Optional[float] = None
    screened_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def loan_score(self) -> Optional[int]:
        """The score to show for the loan: all lines when it is split, else its own."""
        return self.facility_score if self.lines else self.green_score


class RegisterRow(BaseModel):
    """Loan-level line behind the Template 3 aggregates (audit trail)."""
    bank_ref: str
    line: str
    borrower_type: str
    cbj_sector: str
    cbj_section: str
    jngt_sector: str
    activity: str
    jngt_code: str
    amount_jod: float
    eligible_amount_jod: float
    outstanding_jod: float
    granted_on: str
    verdict: str
    rule_status: str
    screened_at: str
