"""Demo cases loaded into an empty database (set DEMO_SEED=0 to disable).

Fictional borrowers. Each case shows one behaviour of the screening engine.
"""
from __future__ import annotations

import os
from datetime import date

from . import db
from . import cbj
from . import workspace as ws
from .engine import load_activities, screen, activity_of
from .evidence import documents, signoff_record
from . import features
from .models import LoanLine, LoanRequest

SOLAR_OK = {"technology": "Solar PV", "capacity_kwp": 120, "annual_generation_kwh": 200000,
            "mounting": "On or adjacent to a building (rooftop, carport, façade)",
            "grid_permit": True, "safety_good_practice": True, "durable_components": True,
            "pv_end_of_life": True, "battery_waste_plan": "No battery financed",
            "climate_risk_screen": True, "env_compliance": True, "sensitive_area": "No",
            "mss_ok": True, "proceeds_to_solar": True}
EV_OK = {"vehicle_category": "M1 passenger car", "powertrain": "Battery electric (BEV)", "condition": "New",
         "annual_km": 15000, "type_approved": True, "battery_eol": True,
         "climate_risk_screen": True, "env_compliance": True, "mss_ok": True,
         "proceeds_to_vehicle": True}
FREIGHT_OK = {"powertrain": "Zero tailpipe CO2: battery electric, hydrogen or equivalent", "fossil_cargo": False,
              "fleet_age_target": "Not applicable: zero-emission vehicle", "fleet_size": 6, "fleet_avg_age": 7,
              "type_approved": True, "waste_ok": True, "climate_risk_screen": True, "env_compliance": True,
              "mss_ok": True, "proceeds_to_vehicles": True}
EE_OK = {"equipment_type": "Air-conditioner / heat pump / HVAC",
         "label_class": "JSMO label: one of the two highest populated classes", "annual_saving_kwh": 18000,
         "no_fossil_lock_in": True, "no_fossil_increase": True, "water_fixtures": "No water appliances", "hazardous_ok": True,
         "cd_waste": "At least 40% by weight reused or recycled", "climate_risk_screen": True,
         "env_compliance": True, "site_ok": True, "timber_70": "At least 70% recycled/reused or FSC/PEFC certified",
         "mss_ok": True, "proceeds_to_equipment": True}
RETRO_AMBER = {"certification": "Lower rating or none", "reduction_20": "Yes, demonstrated",
               "reduction_method": "Utility data adjusted for occupancy/weather (building < 1,000 m²)",
               "energy_reduction_pct": 27, "baseline_kwh": 60000, "water_fixtures": "No water appliances",
               "hazardous_ok": True, "cd_waste": "At least 40% by weight reused or recycled",
               "climate_risk_screen": True, "env_compliance": True, "mss_ok": True, "proceeds_to_retrofit": True}

DEMO_VIN = "VIN EXAMPLE0000000042"   # fictional chassis number, shared by DEMO-04 and DB-...-104

CASES = [
    ("DEMO-01", "Al-Noor Plastics (SME)", "sme", "energy.solar_pv", 85000, "Industrial sector", "Plastic Products", SOLAR_OK),
    ("DEMO-02", "Household rooftop, Irbid", "individual", "energy.solar_pv", 6500, "Housing sector", "Residential",
     {**SOLAR_OK, "capacity_kwp": 8, "annual_generation_kwh": 13500}),
    ("DEMO-03", "Desert Farms (SME)", "sme", "energy.solar_pv", 40000, "Agriculture sector", "Citrus, Fruit, Grains, and Vegetables",
     {**SOLAR_OK, "technology": "Solar PV + diesel/fossil backup (hybrid)"}),
    # EV loans: Template 1 section Not found (Annex 2 rows 54-55 list fuel and hybrid only)
    ("DEMO-04", "Personal car loan, BEV", "individual", "transport.passenger_vehicles", 28000, "Cars Financing", None, EV_OK),
    ("DEMO-05", "Personal car loan, hybrid", "individual", "transport.passenger_vehicles", 24000, "Cars Financing", "Including: Hybrid cars",
     {**EV_OK, "powertrain": "Hybrid (HEV)"}),
    ("DEMO-06", "Petra View Hotel", "sme", "construction.ee_equipment", 32000, "Tourism, Hotels and Restaurants", "Hotels, Restaurants, and Amusement Parks", EE_OK),
    ("DEMO-07", "Clinic building retrofit", "sme", "construction.building_retrofit", 55000, "Services and Public Facilities", "Educational, Healthcare, and Cultural Institutions", RETRO_AMBER),
    ("DEMO-08", "Office retrofit, no evidence", "sme", "construction.building_retrofit", 120000, "Construction, excluding the housing sector", "Private Organizations, Companies and Firms",
     {**RETRO_AMBER, "reduction_20": "No or not demonstrated", "energy_reduction_pct": 15}),
]


# Where a ready case is, when not the default (Capital Governorate, no pin): key -> (governorate, map pin)
SITE = {"wait": ("Capital Governorate", {"lat": 31.9539, "lon": 35.9106}),
        "kba": ("Karak Governorate", {"lat": 31.1853, "lon": 35.7048})}


# Ready demo cases: one per result, each a borrower application the home page opens on the user side and the bank side.
# Fictional people and businesses. (key, reference, borrower, type, activity, amount JD, sector, section, answers)
READY = [
    ("green", "CASE-GREEN", "Hadeel Carpentry", "sme", "energy.solar_pv", 38000,
     "Industrial sector", "Miscellaneous Industries", {**SOLAR_OK, "capacity_kwp": 55, "annual_generation_kwh": 90000,
                                 "employees": 14, "supplier_product": "shams-pv-grid"}),
    ("ev", "CASE-EV", "Lina K. (new electric car)", "individual", "transport.passenger_vehicles", 19000,
     "Cars Financing", None, {**EV_OK, "supplier_product": "masar-bev-new"}),
    # Registered installer, quotation uploaded by the borrower. Grid approval is still Waiting, so Green is provisional.
    ("wait", "CASE-WAIT", "Zaytoon Bakery (rooftop solar)", "sme", "energy.solar_pv", 21000,
     "Industrial sector", "Food and beverage", {**SOLAR_OK, "capacity_kwp": 30, "annual_generation_kwh": 49000, "grid_permit": None,
                                 "employees": 8, "supplier_product": "shams-pv-grid"}),
    # Factory rooftop solar: an SME manufacturer, 250 kWp on the factory roof (below 1 MW: no EIA application).
    ("factory", "CASE-FACTORY", "Al-Bashir Plastics (factory rooftop solar)", "sme", "energy.solar_pv", 145000,
     "Industrial sector", "Plastic Products", {**SOLAR_OK, "capacity_kwp": 250, "annual_generation_kwh": 410000,
                                               "employees": 45, "supplier_product": "shams-pv-grid"}),
    # Factory motors and drives (energy-saving equipment line, Ishara's reading of Act.4, ruling of 21 Dec 2026)
    ("motors", "CASE-MOTORS", "Rawabi Food Industries (motors and drives)", "sme", "construction.ee_equipment", 64000,
     "Industrial sector", "Food and beverage", {**EE_OK, "equipment_type": "Electric motors and variable-speed drives (factory or workshop)", "label_class": "Motor or drive: datasheet shows one of the two highest IE classes (motors IE4 or IE5 under IEC 60034-30-1; variable-speed drives IE2 under IEC 61800-9-2)",
                                                "annual_saving_kwh": 160000, "employees": 60, "supplier_product": "harakeh-ie4-vsd",
                                                # savings and repayment: EXAMPLE values (price as if read from the bill, offer's rate and tenor)
                                                "fin_elec_price": 0.12, "fin_output_jod": 4000, "fin_rate_pct": 7.5, "fin_tenor_months": 60,
                                                "fin_cash_jod": 60000, "fin_debt_jod": 12000,
                                                "cd_waste": "Not applicable: equipment only, no building works",
                                                "timber_70": "Not applicable: equipment only, no building works"}),
    # Trucks and fleets (draft line, businesses only): one electric light truck for a delivery firm.
    ("fleet", "CASE-FLEET", "Nashmi Deliveries (electric light truck)", "sme", "transport.road_freight", 48000,
     "Transport services, including air transport", "Railways and Road Transport",
     {**FREIGHT_OK, "employees": 12, "supplier_product": "qafila-truck-bev"}),
    # Ground-mounted solar inside a Key Biodiversity Area (Karak). The borrower declared "No" for sensitive area;
    # the map check at the pin finds the KBA and high groundwater vulnerability, so the report shows the
    # location findings and the measures D9 and D12. Demo of the DNSH location screen.
    ("kba", "CASE-KBA", "Wadi Karak Farm (ground-mounted solar)", "sme", "energy.solar_pv", 98000,
     "Agriculture sector", None, {**SOLAR_OK, "mounting": "Ground-mounted / standalone site", "capacity_kwp": 150,
                                  "annual_generation_kwh": 255000, "employees": 9, "supplier_product": "shams-pv-grid"}),
    ("amber", "CASE-AMBER", "Al-Shifa Clinic (building retrofit)", "sme", "construction.building_retrofit", 52000,
     "Services and Public Facilities", "Educational, Healthcare, and Cultural Institutions", RETRO_AMBER),
    ("red", "CASE-RED", "Sami T. (hybrid car)", "individual", "transport.passenger_vehicles", 22000,
     "Cars Financing", "Including: Hybrid cars", {**EV_OK, "powertrain": "Hybrid (HEV)"}),
    ("evidence", "CASE-EVIDENCE", "Rana S. (used electric car)", "individual", "transport.passenger_vehicles", 14000,
     "Cars Financing", None, {**EV_OK, "condition": "Used"}),
]


_CARDS = __import__("json").loads((__import__("pathlib").Path(__file__).parent / "data" / "explain.json").read_text(encoding="utf-8"))["cards"]


def seed_ready_cases() -> None:
    """Each case is a borrower application sent to the fictional Demo Bank, so it shows on both sides.
    Tracking code 123456 (no SMS is sent in the demo)."""
    today = date.today()
    for key, ref, name, btype, act, amt, sector, section, answers in READY:
        if ready_case(key):                          # already there: startup tops up cases added after the first seed
            continue
        loan = LoanRequest(bank_ref=ref, borrower_name=name, borrower_type=btype, activity_id=act, amount_jod=amt,
                           cbj_sector=sector, cbj_section=section, governorate=SITE.get(key, ("Capital Governorate",))[0],
                           granted_on=today, answers=answers,
                           purpose=_CARDS.get(act, {}).get("title"))
        from . import evidence_sources as es
        decl = es.make_declaration(load_activities().get(act), answers, name.split(" (")[0])
        if decl:
            loan.answers = {**answers, es.DECLARATION_KEY: decl}
        res = screen(loan)
        meta = {"bank": "demo-bank", "channel": "borrower_link", "sme_token": f"case-{key}", "case": key,
                "district": cbj.example_district(loan.governorate, 0)}
        if key in SITE:
            meta |= {"pin": SITE[key][1]}
        sent = res.verdict.value != "red"            # a Red result has nothing to send: the borrower sees why, and stops
        if sent:
            meta |= {"sent_at": f"{today.isoformat()}T08:00:00+00:00", "ticket": "new",
                     "sme_contact": "07X XXX XXXX (demo)", "sme_code": "123456"}
        lid = db.save(loan, res, meta)
        db.update_meta(lid, app=lid)
        if sent:
            ws.log("demo-bank", lid, "SME (no account)", "borrower", "Sent to bank", "one-time code issued (mock)")


def ready_case(key: str):
    """-> (loan, result, meta) of a ready case, or None."""
    return next((f for f in db.all_files() if f[2].get("case") == key and f[2].get("app") == f[0].id), None)


def seed_if_empty() -> int:
    if os.environ.get("DEMO_SEED", "1") == "0" or db.all_loans():
        return 0
    today = date.today()
    govs = ["Capital Governorate", "Irbid Governorate", "Mafraq Governorate", "Capital Governorate",
            "Zarqa Governorate", "Ma'an Governorate", "Capital Governorate", "Capital Governorate"]
    for i, (ref, name, btype, act, amt, sector, section, answers) in enumerate(CASES):
        loan = LoanRequest(bank_ref=ref, borrower_name=name, borrower_type=btype, activity_id=act,
                           amount_jod=amt, cbj_sector=sector, cbj_section=section, governorate=govs[i % len(govs)],
                           granted_on=today, answers=answers, asset_id=DEMO_VIN if ref == "DEMO-04" else None)
        _save_checked(loan)
    extra = [
        LoanRequest(bank_ref="DEMO-09", borrower_name="Amman Textiles: working capital", borrower_type="sme",
                    purpose_type="general", amount_jod=150000, cbj_sector="Industrial sector",
                    cbj_section="Ready-to-wear Clothing", granted_on=today),
        LoanRequest(bank_ref="DEMO-10", borrower_name="Bakery rooftop solar" if features.MVP else "Bakery: solar + new oven (mixed loan)", borrower_type="sme",
                    activity_id="energy.solar_pv", amount_jod=60000, purpose="Rooftop solar for the bakery",
                    lines=[] if features.MVP else [LoanLine(label="New oven", amount_jod=22000, purpose_type="general")],
                    cbj_sector="Industrial sector", cbj_section="Food and beverage", granted_on=today,
                    answers={**SOLAR_OK, "proceeds_to_solar": True, "capacity_kwp": 60, "annual_generation_kwh": 100000}),
    ]
    for loan in extra:
        _save_checked(loan)
    # Files that came in through the fictional Demo Bank link (borrower-facing), unchecked.
    stamp = f"{today:%y%m%d}"
    bank_files = [
        # Done-when check 1: solar with the grid approval still missing -> Provisional Green + condition
        (LoanRequest(bank_ref=f"DB-{stamp}-101", borrower_name="Zarqa Print House", borrower_type="sme",
                     cbj_sector="Industrial sector", cbj_section="Paper and Paper Products", activity_id="energy.solar_pv", amount_jod=42000, governorate="Zarqa", granted_on=today,
                     answers={**SOLAR_OK, "capacity_kwp": 70, "annual_generation_kwh": 115000,
                              "grid_permit": None, "mss_ok": None}), "2026-12-13T09:12:00+00:00"),
        (LoanRequest(bank_ref=f"DB-{stamp}-102", borrower_name="Lina H. (electric car)", borrower_type="individual", cbj_sector="Cars Financing",
                     activity_id="transport.passenger_vehicles", amount_jod=26000, governorate="Amman",
                     granted_on=today, answers={**EV_OK, "mss_ok": None}), "2026-12-13T10:40:00+00:00"),
        # Done-when check 2: hybrid -> Red with the electric alternative (not sent: nothing to offer)
        (LoanRequest(bank_ref=f"DB-{stamp}-103", borrower_name="Omar K. (hybrid car)", borrower_type="individual", cbj_sector="Cars Financing", cbj_section="Including: Hybrid cars",
                     activity_id="transport.passenger_vehicles", amount_jod=23000, governorate="Irbid",
                     granted_on=today, answers={**EV_OK, "powertrain": "Hybrid (HEV)", "mss_ok": None}), None),
    ]
    banks = iter(["demo-bank", "juniper-bank", "basalt-bank"])
    tickets = iter([("new", None), ("in_review", "Omar (loan officer)"), (None, None)])
    for loan, sent in bank_files:
        slug = next(banks)
        status, who = next(tickets)
        # demo tracking code 123456 (no SMS is sent in the demo)
        meta = {"bank": slug, "channel": "borrower_link", "sme_token": f"demo-{loan.bank_ref}",
                "district": cbj.example_district(loan.governorate, len(loan.bank_ref))}
        if sent:
            meta |= {"sent_at": sent, "ticket": status, "sme_contact": "07X XXX XXXX (demo)", "sme_code": "123456"}
        lid = db.save(loan, screen(loan), meta)
        if sent:
            ws.log(slug, lid, "SME (no account)", "borrower", "Sent to bank", "one-time code issued (mock)")
        if who:
            ws.log(slug, lid, who, "officer", "Ticket → In review")
    # Duplicate-asset example: a second request at the same bank for the car DEMO-04 already financed.
    dup = LoanRequest(bank_ref=f"DB-{stamp}-104", borrower_name="Personal car loan, BEV (second request)", cbj_sector="Cars Financing",
                      borrower_type="individual", activity_id="transport.passenger_vehicles", amount_jod=27500,
                      governorate="Capital Governorate", granted_on=today, answers=EV_OK, asset_id=DEMO_VIN.lower())
    lid = db.save(dup, screen(dup), {"bank": "demo-bank", "channel": "officer", "ticket": "in_review"})
    ws.log("demo-bank", lid, "Omar (loan officer)", "officer", "Ticket → In review")
    # Lapsed: disbursed in August, grid approval promised, never delivered by the 90-day deadline
    lapsed = LoanRequest(bank_ref="DB-260801-044", borrower_name="Madaba Olive Press", borrower_type="sme",
                         activity_id="energy.solar_pv", amount_jod=36000, governorate="Madaba",
                         granted_on=date(2026, 8, 20), answers={**SOLAR_OK, "grid_permit": None})
    res = screen(lapsed)
    checked = {d.key: True for d in documents(load_activities()[lapsed.activity_id], res, {}) if d.grade != "D"}
    db.save(lapsed, res, {"bank": "olive-bank", "ticket": "approved", "channel": "borrower_link", "sent_at": "2026-08-02T08:00:00+00:00",
                          "checked": checked, "approved_at": "2026-08-18", "disbursed_at": "2026-08-20",
                          "proof_deadline": "2026-11-18"})
    seed_ready_cases()
    return len(CASES) + len(extra) + len(bank_files) + 2


def _save_checked(loan: LoanRequest) -> int:
    """Officer-entered demo loans: every document already checked (Confirmed)."""
    res = screen(loan)
    act = activity_of(res)
    checked = {d.key: True for d in documents(act, res, {})}
    meta = {"checked": checked, "channel": "officer", "bank": "demo-bank", "verified_by": "Omar (loan officer)",
            "signoff": signoff_record(res, checked, "Sami (credit risk)", "credit", date.today().isoformat()),
            "ticket": {"green": "approved", "amber": "approved", "red": "rejected"}.get(res.verdict.value, "in_review"),
            "district": cbj.example_district(loan.governorate, len(loan.bank_ref))}
    readings = {"DEMO-01": 96500, "DEMO-02": 5900, "DEMO-06": 7400, "DEMO-07": 7100}  # 6-month kWh (demo)
    if loan.bank_ref in readings:   # monitored after disbursement
        meta |= {"approved_at": "2026-06-10", "disbursed_at": "2026-06-15", "reading_6m": readings[loan.bank_ref]}
    lid = db.save(loan, res, meta)
    if meta["ticket"] in ("approved", "rejected"):
        ws.log("demo-bank", lid, "Omar (loan officer)", "officer", "Documents verified", f"{len(checked)} documents")
        if meta["ticket"] == "approved":
            ws.log("demo-bank", lid, "Sami (credit risk)", "credit", "Green result signed off")
        ws.log("demo-bank", lid, "Omar (loan officer)", "officer",
               "Ticket → " + ("Approved" if meta["ticket"] == "approved" else "Rejected"))
    return lid
