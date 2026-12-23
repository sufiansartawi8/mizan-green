"""Savings and repayment: what the green asset saves, set against the loan instalment.

The idea follows EBRD GEFF project pages (ebrdgeff.com/jordan/projects: energy, water and CO2
saved a year, financial result a year, payback), taken one step further for the credit file:
the yearly saving is set against the new instalment, so the officer sees how much of the
repayment the project pays for itself.

No tariff, price or rate is assumed. Every price comes from the borrower's own bill, every
rate from the bank offer or the borrower; when one is missing the line says so. Not a credit
decision: the bank checks the bills and runs its own cash-flow analysis.
"""
from __future__ import annotations

from typing import Any, Optional

# Keys kept in loan.answers. None of them is a JNGT criterion: they never change the result.
FIELDS = [
    # key, label, unit, help
    ("fin_elec_price", "Electricity price on your bill", "JD per kWh",
     "Total of the last 12 bills divided by the kWh on them. The bank checks it against the bills."),
    ("fin_water_m3", "Water saved", "m³ a year", "From the machine datasheet or the supplier's quotation. Leave empty if none."),
    ("fin_water_price", "Water price on your bill", "JD per m³", "Total of the last 12 water bills divided by the m³ on them."),
    ("fin_other_jod", "Other savings", "JD a year",
     "Maintenance, spare parts, materials or waste no longer paid for, from the quotation. Leave empty if none."),
    ("fin_output_jod", "Extra profit from more output", "JD a year",
     "Optional. Extra units you can make and sell a year x the profit on each unit, from your sales records. GEFF cases often gain most here."),
    ("fin_cost_jod", "Total project cost", "JD", "Equipment, delivery and installation. Leave empty if the loan pays for all of it."),
    ("fin_rate_pct", "Loan rate", "% a year", "From the bank's offer."),
    ("fin_tenor_months", "Repay over", "months", "From the bank's offer."),
    ("fin_cash_jod", "Cash your business has for loan payments today", "JD a year",
     "Optional. Operating profit before interest, tax and depreciation, from your accounts."),
    ("fin_debt_jod", "Loan payments you already make", "JD a year", "Optional. All existing loans together."),
]
KEYS = [f[0] for f in FIELDS]


def _num(v) -> Optional[float]:
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x >= 0 else None


def instalment(principal: float, rate_pct: float, months: int) -> float:
    """Monthly instalment of an equal-instalment (annuity) loan."""
    r = rate_pct / 100 / 12
    if months <= 0:
        return 0.0
    if r == 0:
        return principal / months
    return principal * r / (1 - (1 + r) ** -months)


def clean(form: dict) -> dict:
    """Form values to answers: numbers only, empty clears the value."""
    out = {}
    for k in KEYS:
        if k not in form:
            continue
        v = _num(form.get(k))
        out[k] = v if v is not None and str(form.get(k)).strip() != "" else None
    return out


def compute(loan, impact: dict) -> dict:
    """Yearly savings in JD, the new instalment and what share of it the savings pay.

    Returns {} when there is nothing to show (no kWh estimate and no saving entered)."""
    a: dict[str, Any] = loan.answers or {}
    kwh = (impact or {}).get("kwh")
    price = _num(a.get("fin_elec_price"))
    water = _num(a.get("fin_water_m3"))
    wprice = _num(a.get("fin_water_price"))
    other = _num(a.get("fin_other_jod"))
    output = _num(a.get("fin_output_jod"))
    if not kwh and not water and not other and not output:
        return {}
    lines, missing = [], []
    if kwh:
        if price:
            lines.append({"what": "Electricity", "qty": kwh, "unit": "kWh a year", "price": price, "price_unit": "JD per kWh",
                          "jod": kwh * price, "source": "kWh: estimate in this report; price: the borrower's bill"})
        else:
            missing.append("Electricity price from the bill")
    if water:
        if wprice:
            lines.append({"what": "Water", "qty": water, "unit": "m³ a year", "price": wprice, "price_unit": "JD per m³",
                          "jod": water * wprice, "source": "m³: datasheet or quotation; price: the borrower's bill"})
        else:
            missing.append("Water price from the bill")
    if other:
        lines.append({"what": "Other savings", "qty": None, "unit": "", "price": None, "price_unit": "",
                      "jod": other, "source": "Stated by the borrower from the quotation"})
    saved = sum(x["jod"] for x in lines)                 # bills and running costs only
    if output:
        lines.append({"what": "More output", "qty": None, "unit": "", "price": None, "price_unit": "", "gain": True,
                      "jod": output, "source": "Stated by the borrower: extra units x profit per unit, from sales records"})
    year = saved + (output or 0)
    out = {"lines": lines, "missing": missing, "year": year, "saved": saved, "output": output or 0, "month": year / 12, "kwh": kwh,
           "tco2e": (impact or {}).get("tco2e"), "water": water}

    principal = float(loan.amount_jod)
    cost = _num(a.get("fin_cost_jod")) or principal
    rate = _num(a.get("fin_rate_pct"))
    months = _num(a.get("fin_tenor_months")) or (loan.tenor_months or None)
    out.update({"principal": principal, "cost": cost, "rate": rate, "months": int(months) if months else None})
    if year > 0:
        out["payback_years"] = cost / year
    if rate is None:
        missing.append("Loan rate from the bank's offer")
    if not months:
        missing.append("Repayment period from the bank's offer")
    if rate is not None and months:
        inst = instalment(principal, rate, int(months))
        out["instalment"] = inst
        out["paid_total"] = inst * int(months)
        out["saved_over_term"] = year * int(months) / 12
        out["cover"] = (year / 12) / inst if inst else None          # share of the instalment savings + output gains pay
        out["cover_saved"] = (saved / 12) / inst if inst else None   # bills and running costs alone
        cash, debt = _num(a.get("fin_cash_jod")), _num(a.get("fin_debt_jod")) or 0.0
        if cash:
            new_ds = inst * 12
            out["dscr_without"] = cash / (debt + new_ds)               # the new loan, no savings counted
            out["dscr_with"] = (cash + year) / (debt + new_ds)         # the same, with the savings added
            out["dscr_today"] = cash / debt if debt else None
    out["complete"] = not missing
    return out
