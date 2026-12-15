"""Borrower-facing score card (Credit Karma-style UX): a score, why, and how to raise it.

Uses the same weighted green score as the bank (engine.KIND_WEIGHTS), but counts
unanswered checks as not yet met instead of returning no score, so the SME always
sees a number. A Red result shows 0: a hard fail is never partly green.
"""
from __future__ import annotations

from .engine import KIND_WEIGHTS


def sme_card(act, res, state) -> dict:
    labels = {f.key: f.label for f in act.inputs} if act else {}
    fields = {c.id: c.field for c in act.criteria} if act else {}
    rs = res.results if act else []
    den = sum(KIND_WEIGHTS.get(r.kind, 1) for r in rs) or 1
    got = sum(KIND_WEIGHTS.get(r.kind, 1) for r in rs if r.passed)
    v = res.verdict.value
    score = 0 if v in ("red", "out_of_scope") else round(100 * got / den)
    band = ("Not eligible" if v in ("red", "out_of_scope") else
            "Excellent" if score >= 90 else "Good" if score >= 70 else "Needs work")
    failed = [r for r in rs if r.passed is False]
    pending = [r for r in rs if r.passed is None and r.message.startswith("Answer missing")]
    undecided = [r for r in rs if r.passed is None and not r.message.startswith("Answer missing")]
    if undecided and v not in ("red", "out_of_scope"):
        band = "Needs evidence"
    why = []
    if rs:
        why.append(f"{sum(1 for r in rs if r.passed)} of {len(rs)} green checks met")
    why += [r.message for r in failed][:3]
    if v == "out_of_scope":
        why.append("This loan does not pay for a green project, so it has no green score")
    improve = []
    for r in pending:
        q = labels.get(r.field or fields.get(r.criterion_id), r.description)
        improve.append({"key": r.field or fields.get(r.criterion_id), "text": f"Confirm: {q}", "points": round(100 * KIND_WEIGHTS.get(r.kind, 1) / den)})
    improve.sort(key=lambda x: -x["points"])
    docs = [d.label for d in state.missing if d.source != "bank"]
    return {"score": score, "band": band, "why": why, "improve": improve[:5], "docs": docs, "undecided": undecided}
