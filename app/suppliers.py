"""Supplier product register: a supplier records a product once, and its answers pre-fill the
product questions of a loan that buys it.

Our method, not JNGT text. No rule says a listed supplier means the criteria are met (Not found
in the JNGT or the FAQs). Supplier documents are accepted evidence (FAQ Example 1, p.10; Example 3,
p.11), so the answers are pre-filled and the bank still checks the documents as for any loan.
The demo register is fictional (data/suppliers.json).
"""
from __future__ import annotations

import json
from pathlib import Path



def _plain(x):
    """The register file marks every fictional name and number "(example)". On screen that label sits once,
    on the Demo control and in the page notes, so it is taken off the individual names here."""
    if isinstance(x, str):
        return x.replace(" (example)", "").replace(" (مثال)", "")
    if isinstance(x, list):
        return [_plain(v) for v in x]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    return x


DATA = _plain(json.loads((Path(__file__).parent / "data" / "suppliers.json").read_text(encoding="utf-8")))
ANSWER_KEY = "supplier_product"      # kept with the loan's answers: which product record was used

# Questions a supplier can answer, per activity. From the path map (JNGT_path_map_v4.xlsx, column
# "Who can supply" = Supplier). Site, use of proceeds, permits and safeguards stay with the borrower or the bank.
SUPPLIER_KEYS = {
    "energy.solar_pv": {"technology", "safety_good_practice", "durable_components", "pv_end_of_life",
                        "battery_waste_plan", "capacity_kwp", "annual_generation_kwh"},
    "construction.ee_equipment": {"equipment_type", "label_class", "water_fixtures", "annual_saving_kwh", "hazardous_ok"},
    "transport.passenger_vehicles": {"vehicle_category", "powertrain", "condition", "type_approved", "battery_eol"},
    "transport.road_freight": {"powertrain", "type_approved"},
    "construction.building_retrofit": {"water_fixtures"},
    "construction.new_buildings": {"water_fixtures"},
}


def products(activity_id: str | None = None) -> list[dict]:
    """Every product record, each with its supplier's name."""
    out = []
    for s in DATA["suppliers"]:
        for p in s["products"]:
            if activity_id is None or p["activity_id"] == activity_id:
                out.append({**p, "supplier": s["name"], "supplier_ar": s.get("name_ar"), "supplier_id": s["id"],
                            "listing_url": s.get("listing_url")})
    return out


def product(pid: str | None) -> dict | None:
    return next((p for p in products() if p["id"] == pid), None)


def filled(answers: dict, activity_id: str | None) -> tuple[dict | None, set[str]]:
    """The product record a loan used, and the questions whose answer still equals the record's."""
    p = product((answers or {}).get(ANSWER_KEY))
    if not p or p["activity_id"] != activity_id:
        return None, set()
    return p, {k for k, v in p["answers"].items() if answers.get(k) == v}
