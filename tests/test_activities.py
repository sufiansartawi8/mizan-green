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


EE_OK = dict(equipment_type="LED or other efficient lighting",
             label_class="JSMO label: one of the two highest populated classes",
             no_fossil_increase=True, water_fixtures="No water appliances", hazardous_ok=True,
             cd_waste="Negligible or none (equipment swap only)", climate_risk_screen=True,
             mss_ok=True, proceeds_to_equipment=True)

RETRO_SMALL_AMBER = dict(certification="Lower rating or none", reduction_20="Yes, demonstrated",
                         reduction_method="Utility data adjusted for occupancy/weather (building < 1,000 m²)",
                         water_fixtures="No water appliances", hazardous_ok=True,
                         cd_waste="At least 40% by weight reused or recycled", climate_risk_screen=True,
                         env_compliance=True, mss_ok=True, proceeds_to_retrofit=True)

EV_OK = dict(vehicle_category="M1 passenger car", powertrain="Battery electric (BEV)", condition="New",
             type_approved=True, battery_eol=True, mss_ok=True, proceeds_to_vehicle=True)


def test_ee_top_class_green_and_low_class_red():
    assert screen(mk("construction.ee_equipment", **EE_OK)).verdict == Verdict.green
    assert screen(mk("construction.ee_equipment", **{**EE_OK, "label_class": "JSMO label: lower class"})).verdict == Verdict.red
    assert screen(mk("construction.ee_equipment", **{**EE_OK, "no_fossil_increase": False})).verdict == Verdict.red


def test_retrofit_amber_green_red():
    assert screen(mk("construction.building_retrofit", **RETRO_SMALL_AMBER)).verdict == Verdict.amber
    green = {**RETRO_SMALL_AMBER, "certification": "Jordanian EPC A or A+ (RSS)",
             "reduction_20": "Not needed: Green certification achieved",
             "reduction_method": "Not needed: Green certification achieved"}
    assert screen(mk("construction.building_retrofit", **green)).verdict == Verdict.green
    big_bills = {**RETRO_SMALL_AMBER, "reduction_method": "Utility data only, building >= 1,000 m²"}
    assert screen(mk("construction.building_retrofit", **big_bills)).verdict == Verdict.red
    low = {**RETRO_SMALL_AMBER, "reduction_20": "No or not demonstrated"}
    assert screen(mk("construction.building_retrofit", **low)).verdict == Verdict.red


def test_vehicles():
    assert screen(mk("transport.passenger_vehicles", **EV_OK)).verdict == Verdict.green
    for change in [{"powertrain": "Hybrid (HEV)"}, {"powertrain": "Plug-in hybrid (PHEV)"},
                   {"condition": "Used"}, {"vehicle_category": "Other (bus, truck, heavy vehicle)"}]:
        assert screen(mk("transport.passenger_vehicles", **{**EV_OK, **change})).verdict == Verdict.red, change


def test_catalogue_loads_and_twins_hidden():
    from app.engine import visible_activities
    acts = load_activities()
    assert sum(a.tier == "catalogue" for a in acts.values()) == 51
    guided, cat = visible_activities()
    shown = {a.id for v in cat.values() for a in v}
    assert "cat.energy.a1" not in shown and "cat.agriculture.a1" in shown
    assert len(shown) == 45  # 51 minus 6 guided twins


def test_catalogue_screen_outcomes():
    a = load_activities()["cat.agriculture.a1"]
    sel = next(f for f in a.inputs if f.key == "sc_outcome")
    green = next(o for o in sel.options if "Green" in o)
    r = screen(mk("cat.agriculture.a1", sc_outcome=green, dnsh_ok=True, mss_ok=True))
    assert r.verdict == Verdict.green
    r = screen(mk("cat.agriculture.a1", sc_outcome=green, dnsh_ok=False, mss_ok=True))
    assert r.verdict == Verdict.red


def test_demo_cases(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "d.db"))
    from app import db
    from app.demo import seed_if_empty
    assert seed_if_empty() == 10
    got = {l.bank_ref: r.verdict.value for l, r in db.all_loans()}
    assert got == {"DEMO-09": "out_of_scope", "DEMO-10": "green", "DEMO-01": "green", "DEMO-02": "green", "DEMO-03": "red", "DEMO-04": "green",
                   "DEMO-05": "red", "DEMO-06": "green", "DEMO-07": "amber", "DEMO-08": "red"}
    assert seed_if_empty() == 0


def test_arabic_ui(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "a.db"))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        c.cookies.set("lang", "ar")
        r = c.get("/")
        assert 'dir="rtl"' in r.text and "بدء عملية التحقق من القرض" in r.text
        assert c.get("/start").status_code == 200
        assert c.get("/screen/energy.solar_pv").status_code == 200
        assert c.get("/loan/1").status_code == 200
        assert c.get("/report").status_code == 200
        assert c.get("/rules").status_code == 200


def test_green_score():
    g = screen(mk("transport.passenger_vehicles", **EV_OK))
    assert g.green_score == 100
    assert screen(mk("transport.passenger_vehicles", **{**EV_OK, "powertrain": "Hybrid (HEV)"})).green_score == 0
    a = screen(mk("construction.building_retrofit", **RETRO_SMALL_AMBER))
    assert 0 < a.green_score < 100
    assert screen(mk("transport.passenger_vehicles", **{**EV_OK, "mss_ok": None})).green_score is None


def test_triage_out_of_scope_and_unknown():
    gen = LoanRequest(bank_ref="W", borrower_name="B", borrower_type="sme", purpose_type="general", amount_jod=50000)
    assert screen(gen).verdict == Verdict.out_of_scope
    unk = LoanRequest(bank_ref="U", borrower_name="B", borrower_type="sme", purpose_type="unknown", amount_jod=50000)
    assert screen(unk).verdict == Verdict.insufficient


def test_eligible_amount_split_in_template3():
    from datetime import date
    from app.template3 import compute
    l = mk("transport.passenger_vehicles", **EV_OK)
    l.amount_jod, l.eligible_amount_jod, l.granted_on = 40000, 30000, date(2026, 12, 1)
    f = compute([(l, screen(l))], date(2026, 12, 31))
    assert f.flow_jod == 30000 and f.stock_jod == 30000


def test_training_cases_regression():
    import json
    from pathlib import Path
    p = Path("/mnt/project-files/rules/tests/training_cases.json")
    if not p.exists():
        import pytest; pytest.skip("training cases not available")
    cases = [c for c in json.loads(p.read_text())["cases"] if c.get("answers")]
    acts = load_activities()
    for c in cases:
        if c["activity_id"] not in acts:
            continue
        r = screen(mk(c["activity_id"], **c["answers"]))
        assert r.verdict.value == c["expected_verdict"], (c["id"], r.verdict.value)
    assert len(cases) >= 11


def test_triage_web(tmp_path, monkeypatch):
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "w.db"))
    monkeypatch.setenv("DEMO_SEED", "0")
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        assert c.get("/new").status_code == 200
        assert c.get("/start").status_code == 200
        r = c.post("/submit", data={"borrower_type": "individual", "borrower_name": "H", "bank_ref": "Z1",
                                    "amount_jod": "28000", "purpose_type": "asset", "activity_id": "transport.passenger_vehicles",
                                    "governorate": "Irbid Governorate", "a_vehicle_category": "M1 passenger car",
                                    "a_powertrain": "Battery electric (BEV)", "a_condition": "New", "a_type_approved": "yes",
                                    "a_battery_eol": "yes", "a_mss_ok": "yes", "a_proceeds_to_vehicle": "yes"})
        assert r.status_code == 200 and "Green (aligned)" in r.text
        r = c.post("/submit", data={"borrower_type": "sme", "borrower_name": "W", "bank_ref": "Z2",
                                    "amount_jod": "5000", "purpose_type": "general"})
        assert "Out of scope" in r.text
        r = c.post("/new", data={"purpose_type": "asset", "activity_id": "energy.solar_pv"})
        assert r.status_code == 200 and "/screen/energy.solar_pv" in str(r.url)
        r = c.post("/new", data={"purpose_type": "general", "bank_ref": "WC1", "borrower_name": "X",
                                 "borrower_type": "sme", "amount_jod": "20000"})
        assert r.status_code == 200 and "Out of scope" in r.text
