"""Demo cases loaded into an empty database (set DEMO_SEED=0 to disable).

Fictional borrowers. Each case shows one behaviour of the screening engine.
"""
from __future__ import annotations

import os
from datetime import date

from . import db
from .engine import screen
from .models import LoanRequest

SOLAR_OK = {"technology": "Solar PV", "capacity_kwp": 120, "annual_generation_kwh": 200000,
            "mounting": "On or adjacent to a building (rooftop, carport, façade)",
            "grid_permit": True, "safety_good_practice": True, "durable_components": True,
            "pv_end_of_life": True, "battery_waste_plan": "No battery financed",
            "climate_risk_screen": True, "env_compliance": True, "sensitive_area": "No",
            "mss_ok": True, "proceeds_to_solar": True}
EV_OK = {"vehicle_category": "M1 passenger car", "powertrain": "Battery electric (BEV)", "condition": "New",
         "annual_km": 15000, "type_approved": True, "battery_eol": True, "mss_ok": True,
         "proceeds_to_vehicle": True}
EE_OK = {"equipment_type": "Air-conditioner / heat pump / HVAC",
         "label_class": "JSMO label: one of the two highest populated classes", "annual_saving_kwh": 18000,
         "no_fossil_increase": True, "water_fixtures": "No water appliances", "hazardous_ok": True,
         "cd_waste": "Negligible or none (equipment swap only)", "climate_risk_screen": True,
         "mss_ok": True, "proceeds_to_equipment": True}
RETRO_AMBER = {"certification": "Lower rating or none", "reduction_20": "Yes, demonstrated",
               "reduction_method": "Utility data adjusted for occupancy/weather (building < 1,000 m²)",
               "energy_reduction_pct": 27, "baseline_kwh": 60000, "water_fixtures": "No water appliances",
               "hazardous_ok": True, "cd_waste": "At least 40% by weight reused or recycled",
               "climate_risk_screen": True, "env_compliance": True, "mss_ok": True, "proceeds_to_retrofit": True}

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
    ("DEMO-08", "Office retrofit, no evidence", "corporate", "construction.building_retrofit", 120000, "Construction, excluding the housing sector", "Private Organizations, Companies and Firms",
     {**RETRO_AMBER, "reduction_20": "No or not demonstrated"}),
]


def seed_if_empty() -> int:
    if os.environ.get("DEMO_SEED", "1") == "0" or db.all_loans():
        return 0
    today = date.today()
    for ref, name, btype, act, amt, sector, section, answers in CASES:
        loan = LoanRequest(bank_ref=ref, borrower_name=name, borrower_type=btype, activity_id=act,
                           amount_jod=amt, cbj_sector=sector, cbj_section=section,
                           granted_on=today, answers=answers)
        db.save(loan, screen(loan))
    extra = [
        LoanRequest(bank_ref="DEMO-09", borrower_name="Amman Textiles: working capital", borrower_type="sme",
                    purpose_type="general", amount_jod=150000, cbj_sector="Industrial sector",
                    cbj_section="Ready-to-wear Clothing", granted_on=today),
        LoanRequest(bank_ref="DEMO-10", borrower_name="Bakery: solar + new oven (mixed loan)", borrower_type="sme",
                    activity_id="energy.solar_pv", amount_jod=60000, eligible_amount_jod=38000,
                    cbj_sector="Industrial sector", cbj_section="Food and beverage", granted_on=today,
                    answers={**SOLAR_OK, "proceeds_to_solar": True, "capacity_kwp": 60, "annual_generation_kwh": 100000}),
    ]
    for loan in extra:
        db.save(loan, screen(loan))
    return len(CASES) + len(extra)
