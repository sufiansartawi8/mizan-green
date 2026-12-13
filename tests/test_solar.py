from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.engine import screen
from app.models import LoanRequest, Verdict
from app.template3 import compute

GOOD = {"technology": "Solar PV only", "capacity_kwp": 50, "scheme": "Net metering",
        "grid_permit": True, "safety_compliant": True, "proceeds_to_pv": True,
        "dnsh_declaration": True, "annual_generation_kwh": 85000}


def loan(**answers):
    a = {**GOOD, **answers}
    return LoanRequest(bank_ref="T1", borrower_name="Test Co", borrower_type="sme",
                       activity_id="energy.solar_pv", amount_jod=40000, answers=a,
                       granted_on=date(2026, 11, 1))


def test_complete_solar_is_green():
    r = screen(loan())
    assert r.verdict == Verdict.green
    assert r.uses_draft_rules


def test_fossil_hybrid_is_red():
    r = screen(loan(technology="Solar PV + diesel/fossil backup (hybrid)"))
    assert r.verdict == Verdict.red


def test_no_permit_is_red():
    assert screen(loan(grid_permit=False)).verdict == Verdict.red


def test_missing_answer_is_insufficient():
    assert screen(loan(safety_compliant=None)).verdict == Verdict.insufficient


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
    monkeypatch.setattr("app.db.DB_PATH", str(tmp_path / "t.db"))
    from app.main import app
    return TestClient(app)


def test_web_flow(client):
    assert client.get("/").status_code == 200
    assert client.get("/screen/energy.solar_pv").status_code == 200
    form = {"bank_ref": "W1", "borrower_name": "Web Co", "borrower_type": "sme",
            "amount_jod": "25000", "granted_on": "2026-12-01", "technology": "Solar PV only",
            "capacity_kwp": "30", "scheme": "Net metering", "grid_permit": "yes",
            "safety_compliant": "yes", "proceeds_to_pv": "yes", "dnsh_declaration": "yes"}
    r = client.post("/screen/energy.solar_pv", data=form, follow_redirects=True)
    assert r.status_code == 200 and "Green (aligned)" in r.text
    assert client.get("/report?period_end=2026-12-31").status_code == 200
    x = client.get("/report/template3.xlsx?period_end=2026-12-31&total=1000000")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert client.get("/rules").status_code == 200
