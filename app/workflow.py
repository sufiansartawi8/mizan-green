"""The two workflows, A to Z, over one live example request.

/workflow/sme and /workflow/bank list every step of the real process. "Generate an example"
creates a request with example answers; each step then opens the real screen for that request,
and a step can be filled with example data instead of typed by hand. Nothing here is a mock
screen: the example moves through the same tables and the same routes as any request.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, UTC

from . import applications as apps
from . import db
from . import workspace as ws
from .demo import EE_OK, EV_OK, RETRO_AMBER, SOLAR_OK
from .engine import load_activities, screen, activity_of
from . import features
from .evidence import PROOF_DAYS_DEFAULT, file_state, signoff_record
from .template3 import aligned_amount
from .models import LoanRequest

# Fictional borrowers. Every answer is filled so the example can run to a decision.
EXAMPLES = [
    ("Jabal Amman Bakery", "sme", "energy.solar_pv", 38000, "Capital Governorate", "Rooftop solar panels for the bakery",
     {**SOLAR_OK, "capacity_kwp": 55, "annual_generation_kwh": 92000}),
    ("Aqaba Dive Lodge", "sme", "construction.ee_equipment", 21000, "Aqaba Governorate",
     "Efficient air conditioning and LED lighting", {**EE_OK, "annual_saving_kwh": 26000}),
    ("Salt Dairy Cooperative", "sme", "energy.solar_pv", 64000, "Balqa' Governorate", "Solar panels for the dairy plant",
     {**SOLAR_OK, "capacity_kwp": 95, "annual_generation_kwh": 158000}),
    ("Irbid Courier Services", "sme", "transport.passenger_vehicles", 54000, "Irbid Governorate", "Electric delivery vans",
     {**EV_OK, "vehicle_category": "N1 light commercial vehicle", "annual_km": 30000}),
    ("Madaba Family Clinic", "sme", "construction.building_retrofit", 47000, "Madaba Governorate",
     "Renovation of the clinic building", RETRO_AMBER),
]
# 1x1 PNG: stands in for a phone photo of a document
_PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                     "0000000d49444154789c6360f8cfc0000003010100c9fe92ef0000000049454e44ae426082")


def _state(loan_id: int):
    loan, res = db.get(loan_id)
    meta = db.get_meta(loan_id)
    act = activity_of(res)
    return loan, res, meta, act, file_state(act, res, meta.get("checked", {}), meta)


def create_example() -> tuple[int, str]:
    """A new request as if the SME had just answered every question and attached a quote."""
    k = sum(1 for l, _ in db.all_loans() if (l.bank_ref or "").startswith("MG-"))
    name, btype, act_id, amount, gov, purpose, answers = EXAMPLES[k % len(EXAMPLES)]
    loan = LoanRequest(bank_ref=apps.new_ref("MG"), borrower_name=name, borrower_type=btype,
                       activity_id=act_id, amount_jod=amount, governorate=gov, purpose=purpose,
                       granted_on=date.today(), answers=answers)
    res = screen(loan)
    token = ws.new_token()
    loan_id = db.save(loan, res, {"bank": None, "channel": "borrower_link", "sme_token": token, "example": True})
    db.update_meta(loan_id, app=loan_id)
    _, _, _, _, st = _state(loan_id)
    quote = next((d for d in st.docs if "quotation" in d.label.lower()), None)
    if quote:
        db.add_upload(loan_id, quote.key, "supplier-quote-example.png", "image/png", _PNG)
    return loan_id, token


def _officer(slug: str) -> dict:
    return next(u for u in ws.users(slug) if u["role"] == "officer")


def advance(loan_id: int, step: str, banks: dict, matching_offers) -> None:
    """Fill one step with example data, through the same state changes the real screens make."""
    loan, res, meta, act, st = _state(loan_id)
    today = date.today()
    if step == "send" and not meta.get("sent_at"):
        slugs = [o["bank"]["slug"] for o in matching_offers(res.activity_id)[:1 if features.MVP else 2]]   # MVP: one bank; full: two at once
        apps.send(loan_id, slugs, "07X XXX XXXX (example)")
        return
    slug = meta.get("bank")
    if not slug or not meta.get("sent_at"):
        return
    if step == "upload":
        have = db.uploads_for(loan_id)
        for d in st.docs:
            if d.source != "bank" and not d.checked and d.key not in have:
                apps.upload(loan_id, d.key, f"{d.key[:40]}-example.png", "image/png", _PNG)
    elif step == "verify":
        who = _officer(slug)
        db.update_meta(loan_id, checked={d.key: True for d in st.docs}, verified_by=who["name"],
                       ticket="in_review" if meta.get("ticket") == "new" else meta.get("ticket"))
        ws.log(slug, loan_id, who["name"], "officer", "Documents verified", f"{len(st.docs)} documents")
    elif step == "signoff" and st.status == "verified":
        who = next((u for u in ws.users(slug) if u["role"] == "credit"), None) or {"name": "Credit risk"}
        db.update_meta(loan_id, signoff=signoff_record(res, meta.get("checked", {}), who["name"], "credit",
                                                       datetime.now(UTC).isoformat(timespec="seconds")))
        ws.log(slug, loan_id, who["name"], "credit", "Green result signed off")
    elif step == "approve" and meta.get("ticket") != "approved":
        who = _officer(slug)
        db.update_meta(loan_id, ticket="approved", approved_at=today.isoformat())
        ws.log(slug, loan_id, who["name"], "officer", "Ticket → Approved")
    elif step == "disburse" and not meta.get("disbursed_at"):
        db.update_meta(loan_id, disbursed_at=today.isoformat(),
                       proof_deadline=(today + timedelta(days=PROOF_DAYS_DEFAULT)).isoformat())
        ws.log(slug, loan_id, _officer(slug)["name"], "officer", "Recorded disbursement")


def view(loan_id: int | None) -> dict | None:
    """Everything the two workflow pages show about the example, read from its real state."""
    if not loan_id or not db.get(loan_id):
        return None
    loan, res, meta, act, st = _state(loan_id)
    if not meta.get("example"):
        return None
    ups = db.uploads_for(loan_id)
    borrower_docs = [d for d in st.docs if d.source != "bank"]
    return {
        "loan": loan, "res": res, "meta": meta, "act": act, "state": st, "uploads": ups,
        "n_answers": len([v for v in (loan.answers or {}).values() if v is not None]),
        "n_docs": len(st.docs), "n_checked": sum(1 for d in st.docs if d.checked),
        "n_borrower_docs": len(borrower_docs),
        "n_uploaded": sum(1 for d in borrower_docs if d.key in ups),
        "sent": bool(meta.get("sent_at")), "ticket": meta.get("ticket"),
        "verified": bool(st.docs) and all(d.checked for d in st.docs),
        "approved": meta.get("ticket") == "approved", "disbursed": bool(meta.get("disbursed_at")),
        "signed": st.status == "confirmed", "awaiting": st.status == "verified",
        "counted": st.status == "confirmed" and aligned_amount(loan, res) > 0,
        "counted_jod": aligned_amount(loan, res),
    }
