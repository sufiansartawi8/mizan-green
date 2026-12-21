"""Rule engine: loads activity JSON files and screens a loan request."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from .models import (
    Activity, Criterion, CriterionResult, InputField, LoanRequest, Operator, RuleStatus,
    ScreeningResult, Verdict,
)

RULES_DIR = Path(__file__).parent / "rules"
SCOPE = json.loads((Path(__file__).parent / "data" / "borrower_scope.json").read_text(encoding="utf-8"))
SUNSETS = json.loads((Path(__file__).parent / "data" / "sunsets.json").read_text(encoding="utf-8"))
# One statement of what the loan pays for: the loan's eligible amount. These rule-file
# questions repeat it, so they are not asked; unanswered counts as met (JNGT FAQs v8 Q3.6, p.8).
PROCEEDS_PREFIX = "proceeds_to_"
SC_KINDS = ("eligibility", "technical", "exclusion", "evidence")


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
            extra = SUNSETS.get(a.id)
            if extra and not a.amber_sunset_year:      # years printed in the JNGT, kept outside the rule files
                a = a.model_copy(update={"amber_sunset_year": extra["year"], "amber_sunset_ref": extra["ref"]})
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


def _btype(b) -> str:
    return getattr(b, "value", b) or ""


@lru_cache(maxsize=None)
def scoped(activity_id: str, borrower_type: str = "") -> Optional[Activity]:
    """The activity as it applies to this kind of borrower (data/borrower_scope.json).

    Since 15 Dec 2026 the scope file is empty: every borrower is asked the same questions.
    """
    act = load_activities().get(activity_id)
    if act is None:
        return None
    rule = SCOPE.get(borrower_type) or {}
    skip = set(rule.get("skip_kinds", []))
    extra = [x for x in rule.get("extra", []) if all(f.key != x["input"]["key"] for f in act.inputs)]
    if not skip and not extra:
        return act
    gone = {c.field for c in act.criteria if c.kind in skip}
    keep = {c.field for c in act.criteria if c.kind not in skip}
    return act.model_copy(update={
        "inputs": [f for f in act.inputs if f.key not in gone - keep] + [InputField(**x["input"]) for x in extra],
        "criteria": [c for c in act.criteria if c.kind not in skip] + [Criterion(**x["criterion"]) for x in extra],
    })


def activity_of(res: ScreeningResult) -> Optional[Activity]:
    """The activity behind a result, with the questions its borrower type was asked."""
    return scoped(res.activity_id, res.borrower_type or "") if res.activity_id else None


def asked(act: Activity) -> list[InputField]:
    """Questions to put to a person: everything except the repeated use-of-proceeds one."""
    return [f for f in act.inputs if not f.key.startswith(PROCEEDS_PREFIX)]


def three_results(results: list[CriterionResult], fail_modes: dict[str, str]) -> tuple[str, str, str]:
    """Substantial contribution of the asset (traffic light), DNSH of the asset (yes/no), minimum
    social safeguards of the company (yes/no). 'open' = an answer is still missing;
    'na' = nothing to check (safeguards for an individual or household)."""
    sc = [r for r in results if r.kind in SC_KINDS]
    bad = [r for r in sc if r.passed is False]
    if any(fail_modes.get(r.criterion_id, "red") == "red" for r in bad):
        elig = "red"
    elif any(r.passed is None for r in sc):
        elig = "unknown"
    else:
        elig = "amber" if bad else "green"

    def yes_no(kind: str) -> str:
        rs = [r for r in results if r.kind == kind]
        if not rs:
            return "na"
        if any(r.passed is False for r in rs):
            return "no"
        return "open" if any(r.passed is None for r in rs) else "yes"
    return elig, yes_no("dnsh"), yes_no("mss")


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
    "unknown": (Verdict.insufficient, "Requiring further evidence",
                "Use of proceeds not yet known. Requiring further evidence until the financed asset or project is identified (JNGT FAQs 3.8, p.9)."),
}


def triage(loan: LoanRequest) -> ScreeningResult:
    """Purpose-first step: loans that finance no identifiable JNGT activity."""
    verdict, name, msg = TRIAGE[loan.purpose_type]
    return ScreeningResult(
        loan_id=loan.id, activity_id=None, activity_name=name, jngt_code="-", verdict=verdict,
        results=[CriterionResult(criterion_id="triage.purpose", kind="eligibility", description="Use of proceeds",
                                 passed=None, message=msg, source_ref="JNGT Table 3-2, printed p.16",
                                 basis="jngt", status=RuleStatus.draft)],
        uses_draft_rules=True, borrower_type=_btype(loan.borrower_type),
        eligibility=verdict.value if verdict == Verdict.out_of_scope else "unknown", dnsh="na", safeguards="na",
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
    if res.lines:
        rest = max(loan.amount_jod - sum(ln.amount_jod for ln in loan.lines), 0.0)
        res.facility_score = facility_score([(rest, res)] + [(r.amount_jod or 0.0, r) for r in res.lines])
    return res


def facility_score(pairs: list[tuple[float, ScreeningResult]]) -> Optional[int]:
    """Score of a split loan: each line's own score weighted by its amount (ECO method).

    A line that finances no taxonomy activity scores 0, like a Red line. While any line
    still has an unanswered question there is no score, as for a single loan.
    """
    total = sum(a for a, _ in pairs)
    if total <= 0:
        return None
    got = 0.0
    for amount, r in pairs:
        if r.verdict in (Verdict.red, Verdict.out_of_scope):
            continue
        if r.green_score is None:
            return None
        got += amount * r.green_score
    return round(got / total)


SUNSET_ID = "sunset.amber"


def sunset_closed(act: Activity, granted_on) -> bool:
    """Amber is "available until the specified sunset date" of a year (JNGT, per activity).
    Reading used here (draft): open for loans granted up to 31 December of that year."""
    return bool(act.amber_sunset_year) and granted_on.year > act.amber_sunset_year


def _screen_one(loan: LoanRequest) -> ScreeningResult:
    if loan.purpose_type in TRIAGE or not loan.activity_id:
        return triage(loan if loan.purpose_type in TRIAGE else loan.model_copy(update={"purpose_type": "unknown"}))
    btype = _btype(loan.borrower_type)
    act = scoped(loan.activity_id, btype)
    if act is None:
        raise KeyError(f"Unknown activity {loan.activity_id}")

    types = {f.key: f.type for f in act.inputs}
    answers = {k: _coerce(loan.answers.get(k), t) for k, t in types.items()}
    for k in answers:
        if k.startswith(PROCEEDS_PREFIX) and answers[k] is None:
            answers[k] = True
    missing = [f.key for f in act.inputs if f.required and answers.get(f.key) is None]

    results: list[CriterionResult] = []
    for c in act.criteria:
        v = answers.get(c.field)
        if v is None:
            passed, msg = None, f"Answer missing: {c.field}"
        else:
            passed = _check(c, v)
            msg = "Pass" if passed else c.fail_message
            if not passed and c.on_fail == "unknown":   # the text does not decide: requiring further evidence (FAQ 3.8)
                passed = None
        results.append(CriterionResult(
            criterion_id=c.id, field=c.field, kind=c.kind, description=c.description,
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

    # Sunset date: an activity that only reaches Amber is Red once the Amber route has closed.
    amber_until = None
    if act.amber_sunset_year and any(fail_modes[r.criterion_id] == "amber" for r in failed) and verdict != Verdict.red:
        y = act.amber_sunset_year
        if sunset_closed(act, loan.granted_on):
            results.append(CriterionResult(
                criterion_id=SUNSET_ID, kind="technical", passed=False, basis="jngt", status=RuleStatus.verified,
                description=f"Amber is available until the sunset date of {y}",
                message=f"The Amber route for this activity closed at the end of {y}. "
                        "A loan granted after that is eligible only under the Green criteria.",
                source_ref=act.amber_sunset_ref or "Not found"))
            fail_modes[SUNSET_ID] = "red"
            verdict = Verdict.red
        else:
            amber_until = y

    uses_draft = act.verification.status == RuleStatus.draft or any(
        r.status == RuleStatus.draft for r in results)

    score, breakdown = green_score(results, verdict)
    elig, dnsh, mss = three_results(results, fail_modes)
    return ScreeningResult(
        borrower_type=btype, eligibility=elig, dnsh=dnsh, safeguards=mss, amber_until=amber_until,
        green_score=score, score_breakdown=breakdown,
        loan_id=loan.id, activity_id=act.id, activity_name=act.name,
        jngt_code=act.jngt_code, verdict=verdict, results=results,
        uses_draft_rules=uses_draft, missing_fields=missing,
    )


ELIG_LABEL = {"green": ("Green", "green"), "amber": ("Amber", "amber"), "red": ("Red", "red"),
              "unknown": ("Requiring further evidence", "insufficient_information"),
              "out_of_scope": ("Not in the taxonomy", "out_of_scope")}
YES_NO = {"yes": ("Yes", "green"), "no": ("No", "red"), "open": ("Requiring further evidence", "insufficient_information"),
          "na": ("Not applicable", "out_of_scope")}


def three(res: ScreeningResult) -> list[dict]:
    """The three results as display rows: label, value, colour class and checks met."""
    elig, dnsh, mss = res.eligibility, res.dnsh, res.safeguards
    if elig is None:                       # result saved before the split
        act = activity_of(res)
        elig, dnsh, mss = three_results(res.results, {c.id: c.on_fail for c in act.criteria} if act else {})
        if not act:
            elig = "out_of_scope" if res.verdict == Verdict.out_of_scope else "unknown"

    def count(kinds):
        rs = [r for r in res.results if r.kind in kinds]
        return sum(1 for r in rs if r.passed), len(rs)
    person = res.borrower_type == "individual"
    rows = [("Substantial contribution", "Is the project green?", "The asset financed", ELIG_LABEL[elig], SC_KINDS, ""),
            ("Do No Significant Harm (DNSH)", "Does it avoid harming the environment?", "The asset financed", YES_NO[dnsh],
             ("dnsh",), ""),
            ("Minimum Social Safeguards (MSS)", "Does the company respect labour and safety law?", "The company",
             YES_NO[mss], ("mss",), "")]
    out = []
    for title, plain, scope, (value, css), kinds, note in rows:
        met, total = count(kinds) if res.activity_id else (0, 0)
        out.append({"title": title, "plain": plain, "scope": scope, "value": value, "css": css,
                    "met": met, "total": total, "note": note})
    return out
