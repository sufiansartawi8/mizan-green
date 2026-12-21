"""A fuller example loan book: about a year of green lending at each fictional bank.

Every borrower, amount, date and meter reading here is invented example data. Each loan is
screened by the real engine, so results, documents and report figures are computed, not typed.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from . import db
from . import cbj
from . import workspace as ws
from .demo import EE_OK, EV_OK, RETRO_AMBER, SOLAR_OK
from .engine import load_activities, screen
from .evidence import PROOF_DAYS_DEFAULT, documents, signoff_record
from .models import LoanRequest

GOVS = ["Capital Governorate"] * 5 + ["Irbid Governorate"] * 3 + ["Zarqa Governorate"] * 3 + [
    "Balqa' Governorate", "Madaba Governorate", "Aqaba Governorate", "Karak Governorate", "Mafraq Governorate",
    "Jerash Governorate", "Ajloun Governorate", "Ma'an Governorate", "Tafilah Governorate"]

# (borrower, borrower type, kind, purpose)
BORROWERS = [
    ("Al-Reef Dairy Products", "sme", "solar", "Rooftop solar for the dairy plant"),
    ("Sahab Steel Fabrication", "sme", "solar", "Rooftop solar for the workshop"),
    ("Jordan Valley Packing House", "sme", "solar", "Solar for cold storage"),
    ("Al-Yarmouk Private School", "sme", "solar", "Rooftop solar for the school"),
    ("Dead Sea Salt Works", "sme", "solar", "Solar for the processing line"),
    ("Tala Bay Laundry Services", "sme", "ee", "Heat-pump dryers and efficient motors"),
    ("Jabal Al-Weibdeh Guesthouse", "sme", "ee", "Efficient air conditioning"),
    ("Northern Star Supermarkets", "sme", "ee", "Efficient refrigeration and LED lighting"),
    ("Ruba A. (electric car)", "individual", "ev", "Electric car"),
    ("Khaled S. (electric car)", "individual", "ev", "Electric car"),
    ("Amman Express Delivery", "sme", "van", "Electric delivery vans"),
    ("Al-Hussein Medical Centre", "sme", "retro", "Renovation of the clinic building"),
    ("Irbid Printing Press", "sme", "solar", "Rooftop solar for the print hall"),
    ("Zarqa Bottling Company", "sme", "solar", "Solar for the bottling plant"),
    ("Household rooftop, Salt", "individual", "home", "Home rooftop solar"),
    ("Household rooftop, Marka", "individual", "home", "Home rooftop solar"),
    ("Ajloun Olive Mill", "sme", "solar", "Solar for the olive mill"),
    ("Karak Poultry Farm", "sme", "solar", "Solar for ventilation and feed lines"),
    ("Aqaba Marine Supplies", "sme", "ee", "Efficient chillers"),
    ("Madaba Mosaic Hotel", "sme", "ee", "Efficient air conditioning and lighting"),
    ("Mafraq Greenhouses", "sme", "solar", "Solar for irrigation pumps"),
    ("Sami D. (hybrid car)", "individual", "hybrid", "Hybrid car"),
    ("Petra Road Bakery", "sme", "solar", "Rooftop solar for the bakery"),
    ("Jerash Stone and Marble", "sme", "solar", "Solar for the cutting line"),
    ("Hala M. (electric car)", "individual", "ev", "Electric car"),
    ("City Centre Offices", "sme", "retro", "Renovation of an office building"),
    ("Old Town Offices", "sme", "retro_low", "Renovation of an office building"),
    ("Al-Salam Pharmacy Group", "sme", "ee", "Efficient air conditioning in 6 branches"),
    ("Wadi Musa Camp", "sme", "solar", "Solar with no grid connection yet"),
    ("Tafila Cement Blocks", "sme", "solar", "Rooftop solar for the block plant"),
    ("Household rooftop, Irbid East", "individual", "home", "Home rooftop solar"),
    ("Nour Kindergarten", "sme", "ee", "Efficient air conditioning"),
    ("Capital Courier Fleet", "sme", "van", "Electric delivery vans"),
    ("Ramtha Furniture Factory", "sme", "solar", "Rooftop solar for the factory"),
    ("Sweileh Dental Clinic", "sme", "retro", "Renovation of the clinic"),
    ("Azraq Date Farm", "sme", "solar", "Solar for pumping and cold rooms"),
    ("Yousef R. (electric car)", "individual", "ev", "Electric car"),
    ("Ma'an Glass Workshop", "sme", "ee", "Efficient furnace motors and lighting"),
    ("Household rooftop, Zarqa", "individual", "home", "Home rooftop solar"),
    ("Abdoun Fitness Club", "sme", "ee", "Heat pumps for hot water"),
    ("Russeifa Plastics", "sme", "solar", "Rooftop solar for the moulding hall"),
    ("Dana T. (hybrid car)", "individual", "hybrid", "Hybrid car"),
    ("Balqa Water Bottlers", "sme", "solar", "Solar for the filling line"),
    ("Shmeisani Law Offices", "sme", "retro", "Renovation of an office floor"),
]
# life stage of each loan, in the order the borrowers are dealt to a bank
STAGES = ["live", "live", "live", "live", "live", "approved", "review", "docs", "new", "live", "rejected"]


def _build(kind: str, rnd: random.Random) -> tuple[str, float, dict]:
    if kind in ("solar", "home"):
        kwp = rnd.choice([5, 6, 8, 10]) if kind == "home" else rnd.choice([30, 45, 60, 75, 90, 110, 140])
        return "energy.solar_pv", round(kwp * rnd.uniform(560, 640), -2), {
            **SOLAR_OK, "capacity_kwp": kwp, "annual_generation_kwh": round(kwp * rnd.uniform(1600, 1720), -2)}
    if kind == "ee":
        kwh = rnd.choice([9000, 14000, 21000, 28000, 36000])
        return "construction.ee_equipment", round(kwh * rnd.uniform(1.3, 1.7), -2), {**EE_OK, "annual_saving_kwh": kwh}
    if kind in ("ev", "hybrid", "van"):
        a = {**EV_OK, "annual_km": rnd.choice([12000, 15000, 18000, 30000])}
        if kind == "hybrid":
            a["powertrain"] = "Hybrid (HEV)"
        if kind == "van":
            a["vehicle_category"] = "N1 light commercial vehicle"
        return "transport.passenger_vehicles", rnd.choice([52000, 61000] if kind == "van" else [22000, 26000, 31000]), a
    a = {**RETRO_AMBER, "energy_reduction_pct": rnd.choice([22, 27, 31]), "baseline_kwh": rnd.choice([48000, 60000, 90000])}
    if kind == "retro_low":
        a |= {"reduction_20": "No or not demonstrated", "energy_reduction_pct": 15}
    return "construction.building_retrofit", rnd.choice([38000, 55000, 84000, 110000]), a


# Example CBJ placement (Annex 2, Template 1 columns A and B) for the fictional loan book. Businesses rotate through a few
# plausible sub-sectors; individuals follow cbj.sector_for (our draft). Electric cars have no CBJ sub-row (only fuel and hybrid).
SME_PLACES = [("Industrial sector", "Food and beverage"), ("Industrial sector", "Plastic Products"),
              ("General Trading sector", "Food Trading"), ("Tourism, Hotels and Restaurants", "Hotels, Restaurants, and Amusement Parks"),
              ("Industrial sector", "Miscellaneous Industries"), ("Services and Public Facilities", "Educational, Healthcare, and Cultural Institutions")]


def _cbj_place(i: int, btype: str, act_id: str, answers: dict) -> tuple[str | None, str | None]:
    from . import cbj
    if btype == "individual":
        sector = cbj.sector_for(btype, act_id, None)
        if sector == "Cars Financing":
            return sector, ("Including: Hybrid cars" if "Hybrid" in str(answers.get("powertrain") or "") else None)
        return sector, "Personal Loans"
    return SME_PLACES[i % len(SME_PLACES)]


def seed_book(banks: dict, today: date | None = None) -> int:
    rnd = random.Random(2026)
    today = today or date.today()
    acts = load_activities()
    slugs = list(banks)
    n = 0
    for i, (name, btype, kind, purpose) in enumerate(BORROWERS):
        slug = slugs[i % len(slugs)]
        stage = "rejected" if kind in ("hybrid", "retro_low") else STAGES[(i // len(slugs)) % len(STAGES)]
        if stage == "rejected" and kind not in ("hybrid", "retro_low"):
            stage = "live"
        act_id, amount, answers = _build(kind, rnd)
        if stage in ("docs", "new", "review") and kind in ("solar", "home"):
            answers = {**answers, "grid_permit": None}          # the open question the SME still has to settle
        age = {"live": rnd.randint(45, 400), "approved": rnd.randint(6, 20), "review": rnd.randint(2, 9),
               "docs": rnd.randint(4, 15), "new": rnd.randint(0, 2), "rejected": rnd.randint(10, 200)}[stage]
        sent = today - timedelta(days=age)
        granted = sent + timedelta(days=12) if stage == "live" else today
        walk_in = i % 5 == 4
        ref = f"{banks[slug]['ref_prefix']}-{sent:%y%m%d}-{''.join(rnd.choice('23456789ABCDEFGHJKMNPQRSTUVWXYZ') for _ in range(4))}"
        sector, section = _cbj_place(i, btype, act_id, answers)
        loan = LoanRequest(bank_ref=ref, borrower_name=name, borrower_type=btype, activity_id=act_id, amount_jod=amount,
                           governorate=rnd.choice(GOVS), purpose=purpose, granted_on=min(granted, today), answers=answers,
                           cbj_sector=sector, cbj_section=section)
        res = screen(loan)
        docs = documents(acts[act_id], res, {})
        ticket = {"live": "approved", "approved": "approved", "review": "in_review", "docs": "docs_missing",
                  "new": "new", "rejected": "rejected"}[stage]
        meta = {"bank": slug, "channel": "officer" if walk_in else "borrower_link", "ticket": ticket, "example": True,
                "sent_at": f"{sent.isoformat()}T09:00:00+00:00"}
        if not walk_in:
            meta |= {"sme_token": f"book-{ref}", "sme_code": f"{rnd.randrange(10**6):06d}", "sme_contact": "07X XXX XXXX (example)"}
        if stage in ("live", "approved"):
            meta |= {"checked": {d.key: True for d in docs}, "approved_at": (sent + timedelta(days=9)).isoformat()}
        elif stage in ("review", "docs"):
            meta["checked"] = {d.key: True for d in docs[: len(docs) // 2]}
        if stage == "live":
            meta |= {"disbursed_at": granted.isoformat(),
                     "proof_deadline": (granted + timedelta(days=PROOF_DAYS_DEFAULT)).isoformat()}
            kwh = answers.get("annual_generation_kwh") or answers.get("annual_saving_kwh")
            months = (today - granted).days / 30.4
            if kwh and months >= 6:
                meta["reading_6m"] = round(kwh / 2 * rnd.uniform(0.84, 1.07))
            if kwh and months >= 12:
                meta["reading_12m"] = round(kwh * rnd.uniform(0.88, 1.05))
        officer = next((u["name"] for u in ws.users(slug) if u["role"] == "officer"), "Loan officer")
        credit = next((u["name"] for u in ws.users(slug) if u["role"] == "credit"), "Credit risk")
        if meta.get("checked"):
            meta["verified_by"] = officer
        if stage == "live":        # second key turned; files only "approved" still wait for it
            meta["signoff"] = signoff_record(res, meta["checked"], credit, "credit",
                                             (sent + timedelta(days=8)).isoformat())
        meta.setdefault("district", cbj.example_district(loan.governorate, len(loan.borrower_name)))
        lid = db.save(loan, res, meta)
        if not walk_in:
            db.update_meta(lid, app=lid)
        if walk_in:
            ws.log(slug, lid, officer, "officer", "Added a walk-in application")
        else:
            ws.log(slug, lid, "SME (no account)", "borrower", "Chose this bank's offer and sent")
        if meta.get("checked"):
            ws.log(slug, lid, officer, "officer", "Documents verified", f"{len(meta['checked'])} documents")
        if meta.get("signoff"):
            ws.log(slug, lid, credit, "credit", "Green result signed off")
        if ticket != "new":
            ws.log(slug, lid, officer, "officer", f"Ticket → {ws.TICKET[ticket][0]}")
        if stage == "live":
            ws.log(slug, lid, officer, "officer", "Recorded disbursement")
        n += 1
    return n
