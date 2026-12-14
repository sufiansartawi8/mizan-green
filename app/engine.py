"""Rule engine: loads activity JSON files and screens a loan request."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from .models import (
    Activity, Criterion, CriterionResult, LoanRequest, Operator, RuleStatus,
    ScreeningResult, Verdict,
)

RULES_DIR = Path(__file__).parent / "rules"


# Catalogue entries that have a guided (detailed) version; hidden in the UI.
GUIDED_TWINS = {
    "cat.energy.a1": "energy.solar_pv",
    "cat.construction.a3": "construction.building_retrofit",
    "cat.construction.a4": "construction.ee_equipment",
    "cat.transport.a1": "transport.passenger_vehicles",
    "cat.construction.a1": "construction.new_buildings",
    "cat.transport.a3": "transport.road_freight",
}


@lru_cache
def load_activities() -> dict[str, Activity]:
    """Load every rules/*.json: a single Activity object or a list of them."""
    acts = {}
    for p in sorted(RULES_DIR.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        for item in data if isinstance(data, list) else [data]:
            a = Activity.model_validate(item)
            acts[a.id] = a
    return acts


def visible_activities() -> tuple[list[Activity], dict[str, list[Activity]]]:
    """Guided activities, and catalogue activities grouped by sector (twins hidden)."""
    acts = load_activities()
    guided = [a for a in acts.values() if a.tier == "guided"]
    cat: dict[str, list[Activity]] = {}
    for a in acts.values():
        if a.tier == "catalogue" and GUIDED_TWINS.get(a.id) not in acts:
            cat.setdefault(a.sector, []).append(a)
    return guided, cat


def _coerce(value: Any, ftype: str) -> Any:
    if value is None or value == "":
        return None
    if ftype == "number":
        return float(value)
    if ftype == "boolean":
        if isinstance(value, bool):
            return value
        return str(value).lower() in {"true", "yes", "1", "on"}
    return value


def _check(c: Criterion, v: Any) -> bool:
    op = c.operator
    if op == Operator.eq:
        return v == c.value
    if op == Operator.ne:
        return v != c.value
    if op == Operator.gte:
        return v >= c.value
    if op == Operator.lte:
        return v <= c.value
    if op == Operator.gt:
        return v > c.value
    if op == Operator.lt:
        return v < c.value
    if op == Operator.in_:
        return v in c.value
    if op == Operator.not_in:
        return v not in c.value
    if op == Operator.is_true:
        return v is True
    if op == Operator.is_false:
        return v is False
    if op == Operator.threshold_not_found:
        return False
    raise ValueError(f"Unknown operator {op}")


# Weight per criterion kind: substantial contribution counts double.
KIND_WEIGHTS = {"eligibility": 2, "technical": 2, "exclusion": 2, "dnsh": 1, "mss": 1, "evidence": 1}


def green_score(results: list[CriterionResult], verdict: Verdict) -> tuple[Optional[int], list[dict]]:
    """Explainable 0-100 score: weighted share of criteria passed.

    Red verdict -> 0 (a hard fail is never partly green). Missing answers -> None.
    """
    by_kind: dict[str, list[int]] = {}
    for r in results:
        b = by_kind.setdefault(r.kind, [0, 0])
        b[1] += 1
        b[0] += 1 if r.passed else 0
    breakdown = [{"kind": k, "passed": p, "total": t, "weight": KIND_WEIGHTS.get(k, 1)}
                 for k, (p, t) in by_kind.items()]
    if verdict == Verdict.insufficient:
        return None, breakdown
    if verdict == Verdict.red:
        return 0, breakdown
    num = sum(b["passed"] * b["weight"] for b in breakdown)
    den = sum(b["total"] * b["weight"] for b in breakdown) or 1
    return round(100 * num / den), breakdown


TRIAGE = {
    "general": (Verdict.out_of_scope, "Out of scope",
                "General purpose / working capital: no JNGT activity is financed. Not harmful, not green (JNGT Table 3-2, printed p.16)."),
    "unknown": (Verdict.insufficient, "Unknown",
                "Use of proceeds not yet known. Hold as Unknown until the financed asset or project is identified."),
}


def triage(loan: LoanRequest) -> ScreeningResult:
    """Purpose-first step: loans that finance no identifiable JNGT activity."""
    verdict, name, msg = TRIAGE[loan.purpose_type]
    return ScreeningResult(
        loan_id=loan.id, activity_id=None, activity_name=name, jngt_code="-", verdict=verdict,
        results=[CriterionResult(criterion_id="triage.purpose", kind="eligibility", description="Use of proceeds",
                                 passed=None, message=msg, source_ref="JNGT Table 3-2, printed p.16",
                                 basis="jngt", status=RuleStatus.draft)],
        uses_draft_rules=True,
    )


def screen(loan: LoanRequest) -> ScreeningResult:
    """Screen the loan and, for a split facility, each further line on its own activity."""
    res = _screen_one(loan)
    for ln in loan.lines:
        part = loan.model_copy(update={"lines": [], "activity_id": ln.activity_id, "answers": ln.answers,
                                       "purpose_type": ln.purpose_type, "amount_jod": ln.amount_jod,
                                       "eligible_amount_jod": None})
        r = _screen_one(part)
        r.line_label, r.amount_jod = ln.label, ln.amount_jod
        res.lines.append(r)
    return res


def _screen_one(loan: LoanRequest) -> ScreeningResult:
    if loan.purpose_type in TRIAGE or not loan.activity_id:
        return triage(loan if loan.purpose_type in TRIAGE else loan.model_copy(update={"purpose_type": "unknown"}))
    act = load_activities().get(loan.activity_id)
    if act is None:
        raise KeyError(f"Unknown activity {loan.activity_id}")

    types = {f.key: f.type for f in act.inputs}
    answers = {k: _coerce(loan.answers.get(k), t) for k, t in types.items()}
    missing = [f.key for f in act.inputs if f.required and answers.get(f.key) is None]

    results: list[CriterionResult] = []
    for c in act.criteria:
        v = answers.get(c.field)
        if v is None:
            passed, msg = None, f"Answer missing: {c.field}"
        else:
            passed = _check(c, v)
            msg = "Pass" if passed else c.fail_message
        results.append(CriterionResult(
            criterion_id=c.id, kind=c.kind, description=c.description,
            passed=passed, message=msg, source_ref=c.source_ref,
            basis=c.basis, status=c.verification.status,
        ))

    fail_modes = {c.id: c.on_fail for c in act.criteria}
    failed = [r for r in results if r.passed is False]
    if any(fail_modes[r.criterion_id] == "red" for r in failed):
        verdict = Verdict.red
    elif any(r.passed is None for r in results):
        verdict = Verdict.insufficient
    elif failed:  # only amber-mode failures
        verdict = Verdict.amber
    else:
        verdict = Verdict.green

    uses_draft = act.verification.status == RuleStatus.draft or any(
        r.status == RuleStatus.draft for r in results)

    score, breakdown = green_score(results, verdict)
    return ScreeningResult(
        green_score=score, score_breakdown=breakdown,
        loan_id=loan.id, activity_id=act.id, activity_name=act.name,
        jngt_code=act.jngt_code, verdict=verdict, results=results,
        uses_draft_rules=uses_draft, missing_fields=missing,
    )
