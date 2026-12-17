"""Minimum social safeguards: what evidence is asked for, by borrower type and number of employees.

Our method (draft), on JNGT Box 4-1, printed p.17 and FAQ 3.7, p.8. The result itself still comes from
the rule file's safeguards criterion; this only says what the bank should hold. Individuals skip the step.
"""
from __future__ import annotations

import json
from pathlib import Path

DATA = json.loads((Path(__file__).parent / "data" / "safeguards.json").read_text(encoding="utf-8"))
ANSWER_KEY = "employees"


def employees(answers: dict) -> int | None:
    try:
        v = (answers or {}).get(ANSWER_KEY)
        return int(float(v)) if v not in (None, "") and float(v) >= 0 else None
    except (TypeError, ValueError):
        return None


def depth(borrower_type: str, answers: dict) -> dict:
    """applies False for individuals. Otherwise the band and the evidence lines, each with its source."""
    if borrower_type == "individual":
        return {"applies": False, "label": "Individual or household", "items": [], "employees": None,
                "source": "JNGT Box 4-1, printed p.17 (enterprise level; silent on individuals). Decision of 17 Dec 2026"}
    n = employees(answers)
    if borrower_type == "corporate":
        c = DATA["corporate"]
        items = [{"text": e, "source": c["source"]} for b in DATA["bands"][:1] for e in b["evidence"]]
        return {"applies": True, "label": c["label"], "employees": n, "source": c["source"],
                "items": items + [{"text": e, "source": c["source"]} for e in c["evidence"]]}
    bands = [b for b in DATA["bands"] if n is not None and n >= b["min"]] or DATA["bands"][:1]
    return {"applies": True, "label": bands[-1]["label"] if n is not None else "SME, number of employees not given",
            "employees": n, "source": bands[-1]["source"],
            "items": [{"text": e, "source": b["source"]} for b in bands for e in b["evidence"]]}
