"""The report for one loan: a first page a banker can read in a minute, then the full trail.

We assemble, the bank verifies (decision of 17 Dec 2026). Page 1: result, the three results, where the
evidence comes from, what is still outstanding and who owes it, the Template 3 line. Annex: every line with
its question, answer, evidence source, status and printed page. Nothing is decided here.
"""
from __future__ import annotations

from . import dnsh_tools, eia, safeguards, suppliers
from . import evidence_sources as es
from .engine import SC_KINDS, three
from .evidence import doc_key
from .models import Activity, LoanRequest, ScreeningResult


def _answer(v) -> str:
    if v is True:
        return "Yes"
    if v is False:
        return "No"
    return "Not answered" if v in (None, "") else str(v)


def supplier_doc_keys(loan: LoanRequest, res: ScreeningResult) -> set[str]:
    """Checklist documents that the supplier's product record says the supplier provides."""
    product, _ = suppliers.filled(loan.answers, res.activity_id)
    return {doc_key(d) for d in product["documents"]} if product else set()


def build(loan: LoanRequest, res: ScreeningResult, act: Activity | None, state=None, green_jod: float = 0.0,
          mss_held=(), uploads: dict | None = None) -> dict:
    btype = res.borrower_type or getattr(loan.borrower_type, "value", loan.borrower_type)
    answers = loan.answers or {}
    product, from_supplier = suppliers.filled(answers, res.activity_id)
    labels = {f.key: f.label for f in act.inputs} if act else {}
    hazard = dnsh_tools.hazard_screen(loan.governorate)
    areas = dnsh_tools.protected_areas(loan.governorate)
    docs = {d.key: d for d in state.docs} if state else {}
    uploads = uploads or {}
    share = None
    if loan.eligible_amount_jod is not None and loan.amount_jod:
        share = loan.eligible_amount_jod / loan.amount_jod

    def rows(kinds, annex):
        out = []
        for r in res.results:
            if r.kind not in kinds:
                continue
            k = r.field
            if (k or "").startswith("proceeds_to_") and answers.get(k) in (None, ""):
                # not asked as a question: the loan's eligible amount states it (FAQ 3.6, p.8)
                ans = "Whole loan, as stated by the borrower" if share in (None, 1) else f"Part of the loan: {share:.0%}, as stated by the borrower"
            else:
                ans = _answer(answers.get(k)) if k else ""
            out.append({"question": labels.get(k, r.description), "answer": ans, "evidence": es.line(loan, res, k, docs, uploads),
                        "passed": r.passed, "message": r.message if r.passed is False else "",
                        "source": r.source_ref, "basis": r.basis, "status": r.status.value, "field": k, "annex": annex})
        return out

    green, dnsh, mss = rows(SC_KINDS, 1), rows(("dnsh",), 2), rows(("mss",), 3)
    every = green + dnsh + mss
    counts = [(g, sum(1 for x in every if x["evidence"]["group"] == g)) for g in es.GROUPS]
    for x in every:
        x["evidence"]["simple"] = es.simple(x["evidence"]["group"])
    simple = {s: sum(1 for x in every if x["evidence"]["simple"] == s) for s in es.SIMPLE_ORDER}
    out_all = es.outstanding(loan, res, state, uploads)
    for o in out_all:
        o["simple"] = es.simple(o["status"])
    waiting = [o for o in out_all if o["simple"] == "Waiting"]

    def part(xs):
        return {s: sum(1 for x in xs if x["evidence"]["simple"] == s) for s in es.SIMPLE_ORDER}
    depth = safeguards.depth(btype, answers)
    for i in depth["items"]:
        i["held"] = doc_key(i["text"]) in set(mss_held)
    confirmed = bool(state and state.status == "confirmed" and green_jod > 0)
    fields = {x["field"] for x in dnsh}
    return {
        "three": three(res), "green": green, "dnsh": dnsh, "mss": mss, "counts": [c for c in counts if c[1]], "lines": len(every),
        "outstanding": out_all, "waiting": waiting, "simple": simple,
        "borrower_owes": sum(1 for o in waiting if o["who"] == "Borrower"),
        "parts": [part(green), part(dnsh), part(mss)],
        "supports": [x for x in every if x["passed"] and x["evidence"]["simple"] != "Waiting"][:5],
        "against": [x for x in every if x["passed"] is False],
        "product": product, "from_supplier": sorted(from_supplier),
        "declaration": answers.get(es.DECLARATION_KEY), "declaration_text": es.DECLARATION_TEXT,
        "hazard": hazard if fields & dnsh_tools.HAZARD_FIELDS else None,
        "areas": areas if fields & dnsh_tools.AREA_FIELDS else None,
        "eia": eia.lookup(res.activity_id, answers, loan.governorate) if fields & eia.FIELDS else None,
        "depth": depth, "btype": btype, "draft": res.uses_draft_rules,
        "confirmed": confirmed, "green_jod": green_jod,
    }
