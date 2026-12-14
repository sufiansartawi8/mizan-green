"""Duplicate-asset check: the same asset must not be counted as green twice.

A bank control (ECO method), not a JNGT or CBJ rule. It looks only inside one bank's own
files, never across banks. Two levels:
  same     - both files carry the same asset identifier (chassis number, meter number,
             plot number, quotation number). Blocks the second sign-off.
  possible - same borrower name, same activity and same amount. A warning only.
Rejected files and the other bank copies of the same application are ignored.
"""
from __future__ import annotations

import re

from .models import LoanRequest


def norm(s: str | None) -> str:
    """Identifier or name with case, spaces and punctuation removed."""
    return re.sub(r"[\W_]+", "", (s or "")).upper()


def find(loan: LoanRequest, meta: dict, files) -> list[dict]:
    """Other files of the same bank that look like the same asset. files = db.all_files()."""
    out = []
    aid, name = norm(loan.asset_id), norm(loan.borrower_name)
    for other, _, m in files:
        if other.id == loan.id or m.get("bank") != meta.get("bank") or m.get("ticket") == "rejected":
            continue
        if meta.get("app") and m.get("app") == meta.get("app"):
            continue
        if aid and aid == norm(other.asset_id):
            level = "same"
        elif (loan.activity_id and other.activity_id == loan.activity_id and name and name == norm(other.borrower_name)
              and abs(other.amount_jod - loan.amount_jod) < 1):
            level = "possible"
        else:
            continue
        out.append({"level": level, "id": other.id, "bank_ref": other.bank_ref, "borrower": other.borrower_name,
                    "amount_jod": other.amount_jod})
    return sorted(out, key=lambda d: d["level"] != "same")


def blocking(dups: list[dict]) -> bool:
    return any(d["level"] == "same" for d in dups)
