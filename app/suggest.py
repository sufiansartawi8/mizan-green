"""Green alternatives and near-miss suggestions (T&C clause 1.1, job 4).

Each suggestion cites the criterion's own JNGT reference. Never states a saving
the borrower's data cannot back. Never says "JNGT bans hybrids": JNGT does not
name hybrids; they fail the zero-tailpipe test (printed p.101).
"""
from __future__ import annotations

from .models import LoanRequest, ScreeningResult


def suggestions(loan: LoanRequest, res: ScreeningResult) -> list[dict]:
    out: list[dict] = []
    failed = {r.criterion_id: r for r in res.results if r.passed is False}
    a = loan.answers or {}

    def add(text: str, ref: str, kind: str = "alternative"):
        out.append({"text": text, "source": ref, "kind": kind})

    if res.verdict.value == "out_of_scope":
        add("Working capital is out of scope: not harmful, not green. If part of this loan buys solar, "
            "efficient equipment or an electric vehicle, screen that part as its own green loan.",
            "JNGT Table 3-2, printed p.16", "opportunity")

    if r := failed.get("ev.sc.zero_tailpipe"):
        add(f"A {a.get('powertrain') or 'this'} car does not meet the zero tailpipe CO₂ test, so it is Red. "
            "A new battery-electric or hydrogen fuel-cell car would be Green.", r.source_ref)
    if r := failed.get("freight.sc.zero_tailpipe"):
        add("This is Amber at best. Battery-electric or hydrogen trucks would make the loan Green.", r.source_ref)
    if r := failed.get("solar.sc.technology"):
        add("Diesel or fossil backup is not covered. Solar PV with battery storage instead of the generator "
            "would be screened as Green if the other criteria hold.", r.source_ref)
    if r := failed.get("ee.eco.fossil_boiler"):
        add("A new fossil-fuel boiler is not green equipment. An efficient heat pump in one of the top two "
            "JSMO label classes can qualify.", r.source_ref)

    if r := failed.get("retro.sc.amber_20"):
        pct = a.get("energy_reduction_pct")
        try:
            pct = float(pct) if pct not in (None, "") else None
        except ValueError:
            pct = None
        if pct is not None and pct < 20:
            add(f"Your retrofit saves {pct:g}%. Retrofits qualify as Amber at 20% or more. Ask your energy "
                f"auditor which extra measure closes the {20 - pct:g}-point gap.", r.source_ref, "near_miss")
        else:
            add("Retrofits qualify as Amber when whole-building energy use or GHG intensity falls by 20% or "
                "more. An energy assessment that shows the reduction would change this result.", r.source_ref,
                "near_miss")
    for cid in ("retro.sc.green", "newb.sc.green"):
        if (r := failed.get(cid)) and res.verdict.value in ("amber", "insufficient_information"):
            add("This is Amber. To reach Green the building needs a certificate such as EDGE Level 3 (Zero "
                "Carbon), LEED Gold or an RSS EPC rating of A.", r.source_ref, "near_miss")

    if (res.activity_id == "energy.solar_pv" and a.get("technology") == "Solar PV"
            and res.verdict.value in ("green", "insufficient_information") and not failed):
        add("Add battery storage to the same loan: storage is a separate green activity in the taxonomy.",
            "JNGT Energy Act.10, printed p.86", "add_on")
    return out
