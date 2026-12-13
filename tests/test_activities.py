from app.engine import load_activities, screen
from app.models import LoanRequest, Verdict


def mk(activity, **answers):
    return LoanRequest(bank_ref="X", borrower_name="B", borrower_type="sme",
                       activity_id=activity, amount_jod=10000, answers=answers)


def test_all_rule_files_load():
    acts = load_activities()
    assert {"energy.solar_pv", "construction.ee_equipment", "construction.building_retrofit",
            "transport.passenger_vehicles"} <= set(acts)
    for a in acts.values():
        fields = {f.key for f in a.inputs}
        assert all(c.field in fields for c in a.criteria), a.id


def test_ee_top_class_green_and_low_class_red():
    ok = dict(equipment_type="Efficient lighting", no_fossil_increase=True, label_class="JSMO label: one of the two highest populated classes",
              proceeds_to_equipment=True, dnsh_declaration=True)
    assert screen(mk("construction.ee_equipment", **ok)).verdict == Verdict.green
    ok["label_class"] = "JSMO label: lower class"
    assert screen(mk("construction.ee_equipment", **ok)).verdict == Verdict.red


def test_retrofit_amber_and_red():
    base = dict(method_ok=True, floor_area_m2=400, proceeds_to_retrofit=True, dnsh_declaration=True,
                meets_new_build=False)
    assert screen(mk("construction.building_retrofit", energy_reduction_pct=25, **base)).verdict == Verdict.amber
    base2 = {**base, "meets_new_build": True}
    assert screen(mk("construction.building_retrofit", energy_reduction_pct=45, **base2)).verdict == Verdict.green
    assert screen(mk("construction.building_retrofit", energy_reduction_pct=12, **base)).verdict == Verdict.red


def test_ev_green_hybrid_red():
    assert screen(mk("transport.passenger_vehicles", powertrain="Battery electric (BEV)",
                     condition="New", proceeds_to_vehicle=True, category="M1 passenger car", dnsh_declaration=True)).verdict == Verdict.green
    assert screen(mk("transport.passenger_vehicles", powertrain="Hybrid (HEV)",
                     condition="New", proceeds_to_vehicle=True, category="M1 passenger car", dnsh_declaration=True)).verdict == Verdict.red
    assert screen(mk("transport.passenger_vehicles", powertrain="Plug-in hybrid (PHEV)",
                     condition="New", proceeds_to_vehicle=True, category="M1 passenger car", dnsh_declaration=True)).verdict == Verdict.red
