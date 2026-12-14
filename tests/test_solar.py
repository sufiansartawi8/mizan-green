import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.engine import screen
from app.models import LoanRequest, Verdict
from app.template3 import compute

GOOD = {"technology": "Solar PV", "capacity_kwp": 50,
        "mounting": "On or adjacent to a building (rooftop, carport, façade)",
        "grid_permit": True, "safety_good_practice": True, "durable_components": True,
        "pv_end_of_life": True, "battery_waste_plan": "No battery financed",
        "climate_risk_screen": True, "env_compliance": True, "sensitive_area": "No",
        "mss_ok": True, "proceeds_to_solar": True, "annual_generation_kwh": 85000}

FORM = {k: ("yes" if v is True else str(v)) for k, v in GOOD.items()}


def loan(**answers):
    a = {**GOOD, **answers}
    return LoanRequest(bank_ref="T1", borrower_name="Test Co", borrower_type="sme",
                       activity_id="energy.solar_pv", amount_jod=40000, answers=a,
                       granted_on=date(2026, 11, 1))


def test_complete_solar_is_green():
    r = screen(loan())
    assert r.verdict == Verdict.green
    assert not r.uses_draft_rules      # every rule verified on 15 Dec 2026


def test_fossil_hybrid_is_red():
    r = screen(loan(technology="Solar PV + diesel/fossil backup (hybrid)"))
    assert r.verdict == Verdict.red


def test_battery_without_waste_plan_is_red():
    assert screen(loan(technology="Solar PV + battery storage", battery_waste_plan="No")).verdict == Verdict.red


def test_no_permit_is_red():
    assert screen(loan(grid_permit=False)).verdict == Verdict.red


def test_missing_answer_is_insufficient():
    assert screen(loan(safety_good_practice=None)).verdict == Verdict.insufficient


def test_individual_borrower_supported():
    l = loan()
    l.borrower_type = "individual"
    assert screen(l).verdict == Verdict.green


def test_template3_stock_and_flow():
    g = loan(); g_res = screen(g)
    old = loan(); old.granted_on = date(2026, 3, 1); old_res = screen(old)
    red = loan(technology="Other"); red_res = screen(red)
    f = compute([(g, g_res), (old, old_res), (red, red_res)], date(2026, 12, 31), 1_000_000)
    assert f.stock_jod == 80000 and f.flow_jod == 40000
    assert f.stock_kjod == 80.0 and f.share(f.stock_jod) == 8.0


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_SEED", "0")
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "t.db"))
    from app.main import app
    return TestClient(app)


def test_web_flow(client):
    assert client.get("/").status_code == 200
    assert client.get("/screen/energy.solar_pv").status_code == 200
    form = {"bank_ref": "W1", "borrower_name": "Web Co", "borrower_type": "sme",
            "amount_jod": "25000", "granted_on": "2026-12-01", **FORM}
    r = client.post("/screen/energy.solar_pv", data=form, follow_redirects=True)
    assert r.status_code == 200 and "Provisional Green" in r.text   # documents not yet checked
    assert client.get("/report?period_end=2026-12-31").status_code == 200
    x = client.get("/report/template3.xlsx?period_end=2026-12-31&total=1000000")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert client.get("/rules").status_code == 200


def test_official_annex2_filled(client):
    from io import BytesIO
    from openpyxl import load_workbook
    form = {"bank_ref": "W2", "borrower_name": "Web Co", "borrower_type": "individual",
            "amount_jod": "50000", "granted_on": "2026-12-01", **FORM,
            "cbj_section": "Housing sector | Residential"}
    client.post("/screen/energy.solar_pv", data=form)
    x = client.get("/report/template3.xlsx?period_end=2026-12-31&total=1000000&bank=Demo%20Bank")
    assert load_workbook(BytesIO(x.content))["Green Finance Report "]["B5"].value == 0  # Provisional: not counted
    page = client.get("/loan/1").text
    keys = re.findall(r'name="(doc_[^"]+)"', page)
    assert keys
    r = client.post("/loan/1/checks", data={k: "on" for k in keys}, follow_redirects=True)
    assert "Green awaiting sign-off" in r.text      # first key only: still not counted
    x = client.get("/report/template3.xlsx?period_end=2026-12-31&total=1000000&bank=Demo%20Bank")
    assert load_workbook(BytesIO(x.content))["Green Finance Report "]["B5"].value == 0
    # four-eyes: the user who verified cannot sign off; a credit risk user can
    r = client.post("/loan/1/signoff", data={"action": "sign"}, follow_redirects=True)
    assert "cannot also sign off" in r.text and "Confirmed Green" not in r.text
    from app import workspace as wsp
    wsp.add_user("demo-bank", "Sami (credit risk)", "credit")
    uid = next(u["id"] for u in wsp.users("demo-bank") if u["role"] == "credit")
    r = client.post(f"/loan/1/signoff?user={uid}", data={"action": "sign"}, follow_redirects=True)
    assert "Confirmed Green" in r.text
    wsp.add_user("demo-bank", "Hala (reporting)", "reporting")
    rid = next(u["id"] for u in wsp.users("demo-bank") if u["role"] == "reporting")
    x = client.get(f"/report/template3.xlsx?period_end=2026-12-31&total=1000000&bank=Demo%20Bank&user={rid}")
    wb = load_workbook(BytesIO(x.content))
    ws = wb["Green Finance Report "]
    assert ws["B5"].value == 50.0 and ws["B6"].value == 50.0
    assert abs(ws["C5"].value - 0.05) < 1e-9
    assert wb["Introduction"]["C15"].value == "Demo Bank"
    reg = wb["Loan register"]
    assert reg.cell(2, 4).value == "Housing sector"   # column 2 is the loan line
