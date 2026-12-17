"""The report for one loan: green result, then do no significant harm, then minimum safeguards.

Every line shows the question, the answer, who supplied it (borrower, supplier product record, bank,
or a tool that informed it) and the printed page it rests on. Built from the stored screening result;
nothing is decided here.
"""
from __future__ import annotations

from . import dnsh_tools, safeguards, suppliers
from .engine import SC_KINDS, three
from .evidence import BANK_SIDE_FIELDS
from .models import Activity, LoanRequest, ScreeningResult


def _answer(v) -> str:
    if v is True:
        return "Yes"
    if v is False:
        return "No"
    return "Not answered" if v in (None, "") else str(v)


def build(loan: LoanRequest, res: ScreeningResult, act: Activity | None) -> dict:
    btype = res.borrower_type or getattr(loan.borrower_type, "value", loan.borrower_type)
    product, from_supplier = suppliers.filled(loan.answers, res.activity_id)
    labels = {f.key: f.label for f in act.inputs} if act else {}
    hazard = dnsh_tools.hazard_screen(loan.governorate)
    areas = dnsh_tools.protected_areas(loan.governorate)

    def rows(kinds):
        out = []
        for r in res.results:
            if r.kind not in kinds:
                continue
            k = r.field
            if k in from_supplier:
                who = "Supplier product record"
            elif k in BANK_SIDE_FIELDS:
                who = "Bank"
            elif k in dnsh_tools.HAZARD_FIELDS and hazard:
                who = "Borrower, informed by the hazard lookup"
            elif k in dnsh_tools.AREA_FIELDS:
                who = "Borrower, informed by the protected-area list"
            else:
                who = "Borrower"
            out.append({"question": labels.get(k, r.description), "answer": _answer(loan.answers.get(k)) if k else "",
                        "passed": r.passed, "message": r.message if r.passed is False else "", "who": who,
                        "source": r.source_ref, "basis": r.basis, "status": r.status.value, "field": k})
        return out

    t = three(res)
    dnsh = rows(("dnsh",))
    return {
        "three": t, "green": rows(SC_KINDS), "dnsh": dnsh, "mss": rows(("mss",)),
        "product": product, "from_supplier": sorted(from_supplier),
        "hazard": hazard if any(x["field"] in dnsh_tools.HAZARD_FIELDS for x in dnsh) else None,
        "areas": areas if any(x["field"] in dnsh_tools.AREA_FIELDS for x in dnsh) else None,
        "tool_count": sum(1 for x in dnsh if x["field"] in dnsh_tools.HAZARD_FIELDS | dnsh_tools.AREA_FIELDS),
        "depth": safeguards.depth(btype, loan.answers), "btype": btype,
        "draft": res.uses_draft_rules,
    }
