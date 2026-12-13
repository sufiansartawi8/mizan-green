"""SQLite persistence (demo grade). DB path from MIZAN_DB env var."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager

from .models import LoanRequest, ScreeningResult

DB_PATH = os.environ.get("MIZAN_DB", "mizan.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS loans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  payload TEXT NOT NULL,
  result TEXT NOT NULL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    try:
        c.executescript(SCHEMA)
        yield c
        c.commit()
    finally:
        c.close()


def save(loan: LoanRequest, result: ScreeningResult) -> int:
    with conn() as c:
        cur = c.execute("INSERT INTO loans (payload, result) VALUES (?, ?)",
                        (loan.model_dump_json(), "{}"))
        loan_id = cur.lastrowid
        result.loan_id = loan_id
        loan.id = loan_id
        c.execute("UPDATE loans SET payload=?, result=? WHERE id=?",
                  (loan.model_dump_json(), result.model_dump_json(), loan_id))
        return loan_id


def get(loan_id: int) -> tuple[LoanRequest, ScreeningResult] | None:
    with conn() as c:
        row = c.execute("SELECT payload, result FROM loans WHERE id=?", (loan_id,)).fetchone()
    if not row:
        return None
    return LoanRequest.model_validate_json(row[0]), ScreeningResult.model_validate_json(row[1])


def all_loans() -> list[tuple[LoanRequest, ScreeningResult]]:
    with conn() as c:
        rows = c.execute("SELECT payload, result FROM loans ORDER BY id DESC").fetchall()
    return [(LoanRequest.model_validate_json(p), ScreeningResult.model_validate_json(r)) for p, r in rows]


def clear() -> None:
    with conn() as c:
        c.execute("DELETE FROM loans")
