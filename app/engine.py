"""Rule engine: loads activity JSON files and screens a loan request."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .models import (
    Activity, Criterion, CriterionResult, LoanRequest, Operator, RuleStatus,
    ScreeningResult, Verdict,
)

RULES_DIR = Path(__file__).parent / "rules"


@lru_cache
def load_activities() -> dict[str, Activity]:
    acts = {}
    for p in sorted(RULES_DIR.glob("*.json")):
        a = Activity.model_validate(json.loads(p.read_text(encoding="utf-8")))
        acts[a.id] = a
    return acts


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


def screen(loan: LoanRequest) -> ScreeningResult:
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

    return ScreeningResult(
        loan_id=loan.id, activity_id=act.id, activity_name=act.name,
        jngt_code=act.jngt_code, verdict=verdict, results=results,
        uses_draft_rules=uses_draft, missing_fields=missing,
    )
