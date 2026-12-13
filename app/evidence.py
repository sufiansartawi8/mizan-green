"""Evidence grades, document list, Provisional/Confirmed status and conditions.

ECO method (not JNGT text). Basis in JNGT: simplified/proxy assessment for SMEs
(JNGT p.7); qualitative evidence for smaller projects (p.18); existing bank due
diligence for minimum safeguards (p.17). Loans still missing proof are
"requiring further evidence" and not claimed as aligned (JNGT FAQs v8 Q3.8, p.9).

Grades: A third-party document checked by officer; B borrower or bank document
checked; C borrower declaration only; D missing ("Not sure yet").
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Activity, ScreeningResult, Verdict

THIRD, BORROWER, BANK = "third_party", "borrower", "bank"

# Criterion field -> (document that proves it, who issues it). Draft, ECO mapping.
DOCS: dict[str, tuple[str, str]] = {
    # solar PV
    "technology": ("Supplier quotation: system type, capacity, components and cost split", THIRD),
    "capacity_kwp": ("Supplier quotation: system type, capacity, components and cost split", THIRD),
    "proceeds_to_solar": ("Supplier quotation: system type, capacity, components and cost split", THIRD),
    "grid_permit": ("Distribution company approval (net metering / wheeling) or permit", THIRD),
    "safety_good_practice": ("Installer qualification or completion certificate", THIRD),
    "durable_components": ("Module and inverter datasheets with certifications and warranties", THIRD),
    "pv_end_of_life": ("Supplier take-back or recycling commitment", THIRD),
    "battery_waste_plan": ("Supplier take-back or recycling commitment", THIRD),
    "sensitive_area": ("Borrower declaration: site, climate risk and environmental compliance", BORROWER),
    "climate_risk_screen": ("Borrower declaration: site, climate risk and environmental compliance", BORROWER),
    "env_compliance": ("Borrower declaration: site, climate risk and environmental compliance", BORROWER),
    "mss_ok": ("Bank's existing KYC / E&S due-diligence record", BANK),
    # vehicles
    "vehicle_category": ("Dealer quotation or pro-forma invoice: model, powertrain, new", THIRD),
    "powertrain": ("Dealer quotation or pro-forma invoice: model, powertrain, new", THIRD),
    "condition": ("Dealer quotation or pro-forma invoice: model, powertrain, new", THIRD),
    "proceeds_to_vehicle": ("Dealer quotation or pro-forma invoice: model, powertrain, new", THIRD),
    "proceeds_to_vehicles": ("Dealer quotation or pro-forma invoice: model, powertrain, new", THIRD),
    "type_approved": ("Vehicle registration or type approval", THIRD),
    "battery_eol": ("Dealer or manufacturer battery take-back statement", THIRD),
    "fossil_cargo": ("Borrower declaration: cargo carried and waste handling", BORROWER),
    "waste_ok": ("Borrower declaration: cargo carried and waste handling", BORROWER),
    "fleet_age_target": ("Fleet register with vehicle ages", BORROWER),
    # buildings and equipment
    "certification": ("Green building certificate or RSS energy performance certificate", THIRD),
    "third_party": ("Green building certificate or RSS energy performance certificate", THIRD),
    "reduction_20": ("Energy assessment showing the whole-building reduction", THIRD),
    "reduction_method": ("Energy assessment showing the whole-building reduction", THIRD),
    "water_fixtures": ("Contractor statement: fixtures, hazardous materials, waste", THIRD),
    "hazardous_ok": ("Contractor statement: fixtures, hazardous materials, waste", THIRD),
    "cd_waste": ("Contractor statement: fixtures, hazardous materials, waste", THIRD),
    "brownfield": ("Site and materials statement from contractor or consultant", THIRD),
    "site_ok": ("Site and materials statement from contractor or consultant", THIRD),
    "timber_70": ("Site and materials statement from contractor or consultant", THIRD),
    "proceeds_to_retrofit": ("Contractor or supplier quotation: scope and cost split", THIRD),
    "proceeds_to_building": ("Contractor or supplier quotation: scope and cost split", THIRD),
    "proceeds_to_equipment": ("Supplier quotation: model and efficiency label or benchmark", THIRD),
    "equipment_type": ("Supplier quotation: model and efficiency label or benchmark", THIRD),
    "label_class": ("Supplier quotation: model and efficiency label or benchmark", THIRD),
    "no_fossil_increase": ("Borrower declaration: no increase in fossil fuel use", BORROWER),
    # catalogue tier
    "sc_outcome": ("Evidence for the Green/Amber criterion (see taxonomy wording)", THIRD),
    "dnsh_ok": ("Borrower DNSH declaration or E&S assessment", BORROWER),
}

# Fields the borrower is not asked on the bank's public link: the bank holds the proof.
BANK_SIDE_FIELDS = {k for k, (_, src) in DOCS.items() if src == BANK}


def doc_key(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:60]


@dataclass
class DocItem:
    key: str
    label: str
    source: str
    criteria: list[str]
    checked: bool
    grade: str            # A B C D

    @property
    def ok(self) -> bool:
        return self.grade in ("A", "B")


@dataclass
class FileState:
    status: str                       # confirmed | provisional | final | unknown
    headline: str                     # e.g. "Provisional Green"
    potential: str | None             # verdict if every pending item is proven
    docs: list[DocItem] = field(default_factory=list)

    @property
    def missing(self) -> list[DocItem]:
        return [d for d in self.docs if not d.ok]

    @property
    def conditions(self) -> list[str]:
        return [d.label for d in self.missing]


def documents(act: Activity | None, res: ScreeningResult, checked: dict[str, bool]) -> list[DocItem]:
    if act is None:
        return []
    fields = {c.id: c.field for c in act.criteria}
    out: dict[str, DocItem] = {}
    for r in res.results:
        if r.passed is False:      # failed on the borrower's own answers: no document fixes it
            continue
        f = fields.get(r.criterion_id)
        label, src = DOCS.get(f, (f"Evidence for: {r.description[:80]}", BORROWER))
        k = doc_key(label)
        d = out.setdefault(k, DocItem(k, label, src, [], bool(checked.get(k)), "C"))
        d.criteria.append(r.criterion_id)
        if r.passed is None:
            d.grade = "D"
    for d in out.values():
        if d.checked:
            d.grade = "A" if d.source == THIRD else "B"
        elif d.source == BANK and d.grade == "C":
            d.grade = "D"          # bank-side proof is never a borrower declaration
    order = {"D": 0, "C": 1, "B": 2, "A": 3}
    return sorted(out.values(), key=lambda d: order[d.grade])


def potential_verdict(res: ScreeningResult) -> str | None:
    """Verdict if every pending answer is later proven. Insufficient only arises with no red failure."""
    if res.verdict != Verdict.insufficient or not res.activity_id:
        return None
    return "amber" if any(r.passed is False for r in res.results) else "green"


PROOF_DAYS_DEFAULT = 90   # bank setting (example), days after first disbursement to deliver missing proof


def is_lapsed(meta: dict | None, today=None) -> bool:
    """Proof promised but not delivered by the deadline (design doc, 'Lapse rule')."""
    from datetime import date
    meta = meta or {}
    dl = meta.get("proof_deadline")
    return bool(dl) and (today or date.today()).isoformat() > dl


def file_state(act: Activity | None, res: ScreeningResult, checked: dict[str, bool] | None = None,
               meta: dict | None = None) -> FileState:
    docs = documents(act, res, checked or {})
    v = res.verdict.value
    if v in ("red", "out_of_scope"):
        return FileState("final", "", None, docs)
    pot = potential_verdict(res)
    if v == "insufficient_information":
        if pot is None:
            return FileState("unknown", "Unknown", None, docs)
        if is_lapsed(meta):
            return FileState("lapsed", "Lapsed", pot, docs)
        return FileState("provisional", f"Provisional {pot.title()}", pot, docs)
    if all(d.ok for d in docs):
        return FileState("confirmed", f"Confirmed {v.title()}", v, docs)
    if is_lapsed(meta):
        return FileState("lapsed", "Lapsed", v, docs)
    return FileState("provisional", f"Provisional {v.title()}", v, docs)
