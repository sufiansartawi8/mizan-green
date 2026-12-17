"""One SME application, followed with several banks at once.

The SME answers once. Each bank it sends to gets its own copy of the file (own ticket, own
document checks, own log), so banks never see each other's work. The copies share one
application id, one reference and one tracking code, so the SME sees them side by side.
"""
from __future__ import annotations

import secrets
from datetime import UTC, date, datetime

from . import db
from . import workspace as ws
from .engine import screen

_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # no 0/O, 1/I/L


def new_ref(prefix: str = "MG") -> str:
    """Application reference, always generated: prefix, date, four random characters. Never typed by hand."""
    taken = {l.bank_ref for l, _ in db.all_loans()}
    while True:
        ref = f"{prefix}-{date.today():%y%m%d}-{''.join(secrets.choice(_ALPHABET) for _ in range(4))}"
        if ref not in taken:
            return ref


def app_id(loan_id: int, meta: dict) -> int:
    return int(meta.get("app") or loan_id)


def files(aid: int) -> list[tuple]:
    """Every bank copy of the application, oldest first. The first one is the SME's own file."""
    rows = [(l, r, m) for l, r, m in db.all_files() if l.id == aid or m.get("app") == aid]
    return sorted(rows, key=lambda x: x[0].id)


def sent(aid: int) -> list[tuple]:
    return [(l, r, m) for l, r, m in files(aid) if m.get("bank") and m.get("sent_at")]


def send(aid: int, slugs: list[str], contact: str) -> list[str]:
    """Send the application to each bank not yet holding it. Returns the banks added."""
    rows = files(aid)
    if not rows:
        return []
    root, root_res, root_meta = rows[0]
    have = {m.get("bank") for _, _, m in rows if m.get("sent_at")}
    code = root_meta.get("sme_code") or ws.new_code()
    contact = contact or root_meta.get("sme_contact") or ""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    added = []
    for slug in slugs:
        if slug in have:
            continue
        if not root_meta.get("sent_at"):            # first bank takes the SME's own file
            root_meta = db.update_meta(root.id, app=aid, bank=slug, sent_at=now, ticket="new",
                                       sme_contact=contact, sme_code=code)
            lid = root.id
        else:
            copy = root.model_copy(deep=True)
            copy.id = None
            res = screen(copy)
            keep = {k: root_meta[k] for k in ("channel", "sme_token", "example") if k in root_meta}
            lid = db.save(copy, res, {**keep, "app": aid, "bank": slug, "sent_at": now, "ticket": "new",
                                      "sme_contact": contact, "sme_code": code})
            db.copy_uploads(root.id, lid)
        ws.log(slug, lid, "SME (no account)", "borrower", "Chose this bank's offer and sent",
               "one-time code issued (mock)")
        have.add(slug)
        added.append(slug)
    return added


def answer(aid: int, changes: dict) -> None:
    """The SME settles open questions: every bank copy is screened again with the new answers."""
    for loan, _, meta in files(aid):
        loan.answers = {**(loan.answers or {}), **changes}
        db.update_loan(loan.id, loan, screen(loan))
        if meta.get("sent_at"):
            ws.log(meta["bank"], loan.id, "SME (no account)", "borrower", "Answered open questions",
                   "Declaration signed" if list(changes) == ["declaration"] else ", ".join(changes)[:200])


def upload(aid: int, doc_key: str, filename: str, ctype: str, data: bytes) -> None:
    """One upload reaches every bank the application is with."""
    for loan, _, meta in files(aid):
        db.add_upload(loan.id, doc_key, filename, ctype, data)
        if meta.get("sent_at"):
            ws.log(meta["bank"], loan.id, "SME (no account)", "borrower", "Uploaded document", filename[:80])
