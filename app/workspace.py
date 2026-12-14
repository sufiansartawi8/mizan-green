"""Bank workspaces: users with roles, ticket statuses, audit log, bank settings.

One workspace per bank, several named users, so every approval is traceable to a
person. Two keys on every green result: the loan officer prepares and verifies, a second
person (credit risk, or the admin) signs off. Nobody signs off their own verification (the audit trail behind the Template 3 figures). Demo: users are picked with a
switcher, no password. Production: the bank's own SSO / login.
"""
from __future__ import annotations

import json
import secrets

from . import db

ROLES = {"admin": "Admin", "officer": "Loan officer", "credit": "Credit risk", "reporting": "Reporting"}
CAN = {  # role -> actions
    "admin": {"work_ticket", "report", "admin", "signoff"},
    "officer": {"work_ticket"},
    # second key: signs off the green result the officer prepared (never their own work)
    "credit": {"signoff"},
    "reporting": {"report"},
}

TICKET = {  # status -> (label, pill class)
    "new": ("New", "out_of_scope"),
    "in_review": ("In review", "amber"),
    "docs_missing": ("Docs missing", "red"),
    "approved": ("Approved", "green"),
    "rejected": ("Rejected", "insufficient_information"),
}
SME_STATUS = {  # what the SME sees
    "new": "Received. A loan officer will pick it up soon.",
    "in_review": "A loan officer is reviewing your request.",
    "docs_missing": "The bank needs more documents. Upload them below.",
    "approved": "Approved by the bank, subject to the conditions below.",
    "rejected": "The bank could not approve this request. It will contact you.",
}

DEMO_USERS = [("Rania (admin)", "admin"), ("Omar (loan officer)", "officer"),
              ("Dina (loan officer)", "officer"), ("Sami (credit risk)", "credit"), ("Hala (reporting)", "reporting")]


def seed_users(banks) -> None:
    with db.conn() as c:
        if c.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            return
        for slug in banks:
            for name, role in DEMO_USERS:
                c.execute("INSERT INTO users (bank, name, role) VALUES (?,?,?)", (slug, name, role))


def users(bank: str) -> list[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT id, name, role FROM users WHERE bank=? ORDER BY id", (bank,)).fetchall()
    return [{"id": i, "name": n, "role": r, "role_label": ROLES[r]} for i, n, r in rows]


def add_user(bank: str, name: str, role: str) -> None:
    if role not in ROLES or not name.strip():
        return
    with db.conn() as c:
        c.execute("INSERT INTO users (bank, name, role) VALUES (?,?,?)", (bank, name.strip()[:60], role))


def get_user(uid) -> dict | None:
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return None
    with db.conn() as c:
        r = c.execute("SELECT id, bank, name, role FROM users WHERE id=?", (uid,)).fetchone()
    return {"id": r[0], "bank": r[1], "name": r[2], "role": r[3], "role_label": ROLES[r[3]]} if r else None


def log(bank: str | None, loan_id: int | None, actor: str, role: str, action: str, detail: str = "") -> None:
    with db.conn() as c:
        c.execute("INSERT INTO audit (bank, loan_id, actor, role, action, detail) VALUES (?,?,?,?,?,?)",
                  (bank, loan_id, actor, role, action, detail[:300]))


def audit(bank: str | None = None, loan_id: int | None = None, limit: int = 100) -> list[dict]:
    q, args = "SELECT at, actor, role, action, detail, loan_id FROM audit WHERE 1=1", []
    if bank:
        q += " AND bank=?"; args.append(bank)
    if loan_id is not None:
        q += " AND loan_id=?"; args.append(loan_id)
    with db.conn() as c:
        rows = c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
    return [{"at": a, "actor": b, "role": r, "action": x, "detail": d, "loan_id": l} for a, b, r, x, d, l in rows]


def bank_overrides(slug: str) -> dict:
    with db.conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (f"bank:{slug}",)).fetchone()
    return json.loads(r[0]) if r else {}


def save_bank_overrides(slug: str, data: dict) -> None:
    with db.conn() as c:
        c.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (f"bank:{slug}", json.dumps(data)))


def get_setting(key: str):
    with db.conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]) if r else None


def set_setting(key: str, value) -> None:
    with db.conn() as c:
        c.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, json.dumps(value)))


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def new_token() -> str:
    return secrets.token_urlsafe(16)
