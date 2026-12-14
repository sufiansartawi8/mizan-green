"""SQLite persistence (demo grade). DB path from MIZAN_DB env var."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager

from .models import LoanRequest, ScreeningResult

DB_PATH = os.environ.get("MIZAN_DB", "mizan.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bank TEXT NOT NULL,
  name TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  bank TEXT,
  loan_id INTEGER,
  actor TEXT NOT NULL,
  role TEXT NOT NULL,
  action TEXT NOT NULL,
  detail TEXT,
  at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uploads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  loan_id INTEGER NOT NULL,
  doc_key TEXT NOT NULL,
  filename TEXT NOT NULL,
  content_type TEXT NOT NULL,
  data BLOB NOT NULL,
  uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP
);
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
        cols = [r[1] for r in c.execute("PRAGMA table_info(loans)")]
        if "meta" not in cols:
            c.execute("ALTER TABLE loans ADD COLUMN meta TEXT NOT NULL DEFAULT '{}'")
        yield c
        c.commit()
    finally:
        c.close()


def save(loan: LoanRequest, result: ScreeningResult, meta: dict | None = None) -> int:
    with conn() as c:
        cur = c.execute("INSERT INTO loans (payload, result, meta) VALUES (?, ?, ?)",
                        (loan.model_dump_json(), "{}", json.dumps(meta or {})))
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


def get_meta(loan_id: int) -> dict:
    """File state outside the screening: bank, channel, sent_at, document checks, officer notes."""
    with conn() as c:
        row = c.execute("SELECT meta FROM loans WHERE id=?", (loan_id,)).fetchone()
    return json.loads(row[0] or "{}") if row else {}


def update_meta(loan_id: int, **changes) -> dict:
    meta = get_meta(loan_id) | changes
    with conn() as c:
        c.execute("UPDATE loans SET meta=? WHERE id=?", (json.dumps(meta), loan_id))
    return meta


def all_files() -> list[tuple[LoanRequest, ScreeningResult, dict]]:
    with conn() as c:
        rows = c.execute("SELECT payload, result, meta FROM loans ORDER BY id DESC").fetchall()
    return [(LoanRequest.model_validate_json(p), ScreeningResult.model_validate_json(r), json.loads(m or "{}"))
            for p, r, m in rows]


def clear() -> None:
    with conn() as c:
        c.execute("DELETE FROM loans")
        c.execute("DELETE FROM uploads")
        c.execute("DELETE FROM audit")
        c.execute("DELETE FROM settings")
        c.execute("DELETE FROM users")
        c.execute("DELETE FROM sqlite_sequence WHERE name IN ('loans', 'uploads', 'audit', 'users')")


def set_outstanding(loan_id: int, outstanding_jod: float | None) -> None:
    """Balance at period end, from the bank's loan export. None = fall back to the loan amount."""
    with conn() as c:
        row = c.execute("SELECT payload FROM loans WHERE id=?", (loan_id,)).fetchone()
        if not row:
            return
        payload = json.loads(row[0])
        payload["outstanding_jod"] = outstanding_jod
        c.execute("UPDATE loans SET payload=? WHERE id=?", (json.dumps(payload), loan_id))


def add_upload(loan_id: int, doc_key: str, filename: str, content_type: str, data: bytes) -> int:
    with conn() as c:
        return c.execute("INSERT INTO uploads (loan_id, doc_key, filename, content_type, data) VALUES (?,?,?,?,?)",
                         (loan_id, doc_key, filename, content_type, data)).lastrowid


def uploads_for(loan_id: int) -> dict[str, list[dict]]:
    """doc_key -> [{id, filename, uploaded_at}] (no file bytes)."""
    with conn() as c:
        rows = c.execute("SELECT id, doc_key, filename, uploaded_at FROM uploads WHERE loan_id=? ORDER BY id",
                         (loan_id,)).fetchall()
    out: dict[str, list[dict]] = {}
    for i, k, f, t in rows:
        out.setdefault(k, []).append({"id": i, "filename": f, "uploaded_at": t})
    return out


def get_upload(upload_id: int):
    with conn() as c:
        return c.execute("SELECT loan_id, filename, content_type, data FROM uploads WHERE id=?",
                         (upload_id,)).fetchone()


def update_loan(loan_id: int, loan: LoanRequest, result: ScreeningResult) -> None:
    loan.id = loan_id
    result.loan_id = loan_id
    with conn() as c:
        c.execute("UPDATE loans SET payload=?, result=? WHERE id=?",
                  (loan.model_dump_json(), result.model_dump_json(), loan_id))


def copy_uploads(src_loan_id: int, dst_loan_id: int) -> None:
    with conn() as c:
        c.execute("INSERT INTO uploads (loan_id, doc_key, filename, content_type, data) "
                  "SELECT ?, doc_key, filename, content_type, data FROM uploads WHERE loan_id=?",
                  (dst_loan_id, src_loan_id))
