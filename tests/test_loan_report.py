"""Report for one loan: supplier pre-fill, DNSH tool lookups, safeguards by employees."""
from fastapi.testclient import TestClient

from app import dnsh_tools, features, safeguards, suppliers
from app.engine import load_activities, screen
from app.loan_report import build
from app.models import LoanRequest


def test_supplier_records_only_answer_supplier_questions_with_valid_options():
    acts = load_activities()
    assert suppliers.products()
    for p in suppliers.products():
        act = acts[p["activity_id"]]
        fields = {f.key: f for f in act.inputs}
        assert set(p["answers"]) <= suppliers.SUPPLIER_KEYS[act.id], p["id"]
        for k, v in p["answers"].items():
            assert k in fields, (p["id"], k)
            if fields[k].type == "select":
                assert v in fields[k].options, (p["id"], k, v)
        # never site, safeguards or use-of-proceeds answers
        assert not {"mss_ok", "climate_risk_screen", "env_compliance", "sensitive_area", "grid_permit"} & set(p["answers"])
    assert "(example)" in suppliers.DATA["suppliers"][0]["name"]


def test_supplier_prefill_is_evidence_not_a_pass():
    """Only the supplier's answers: the borrower and bank questions stay open, so no green result."""
    p = suppliers.product("shams-pv-grid")
    loan = LoanRequest(bank_ref="S", borrower_name="x", borrower_type="sme", activity_id="energy.solar_pv",
                       amount_jod=1000, answers={**p["answers"], suppliers.ANSWER_KEY: p["id"]})
    r = screen(loan)
    assert r.verdict.value == "insufficient_information"
    got, keys = suppliers.filled(loan.answers, loan.activity_id)
    assert got["id"] == p["id"] and keys == set(p["answers"])
    loan.answers["technology"] = "Other"            # changed later: no longer shown as the supplier's answer
    assert "technology" not in suppliers.filled(loan.answers, loan.activity_id)[1]


def test_hazard_lookup_covers_every_governorate_and_protected_list_is_sourced():
    from app.main import GOVERNORATES
    for g in GOVERNORATES:
        h = dnsh_tools.hazard_screen(g)
        assert h and h["rows"] and h["url"].startswith("https://thinkhazard.org/") and not h["live"], g
    assert dnsh_tools.hazard_screen(None) is None
    a = dnsh_tools.protected_areas("Mafraq Governorate")
    assert a["here"] == ["Burqu Nature Reserve"] and "rscn.org.jo" in a["source"] and len(a["unplaced"]) == 7


def test_safeguards_depth_by_borrower_and_employees():
    assert safeguards.depth("individual", {})["applies"] is False
    assert len(safeguards.depth("sme", {"employees": "4"})["items"]) == 2
    assert len(safeguards.depth("sme", {"employees": 14})["items"]) == 3
    assert len(safeguards.depth("sme", {"employees": 30})["items"]) == 4
    assert safeguards.depth("sme", {})["label"] == "SME, number of employees not given"
    ind = screen(LoanRequest(bank_ref="I", borrower_name="x", borrower_type="individual", amount_jod=1,
                             activity_id="transport.passenger_vehicles", answers={}))
    assert ind.safeguards == "na" and all(r.kind != "mss" for r in ind.results)


def test_report_opens_on_both_sides_for_the_green_example(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    from app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        loan, res, _ = ready_case("green")
        rep = build(loan, res, load_activities()[res.activity_id])
        assert rep["product"]["id"] == "shams-pv-grid" and len(rep["from_supplier"]) == 5
        assert rep["hazard"] and rep["areas"] and rep["tool_count"] == 2 and rep["depth"]["employees"] == 14
        c.get("/demo/case/green/bank", follow_redirects=True)
        page = c.get(f"/loan/{loan.id}/report").text
        for s in ("Green loan report", "Supplier product record", "Climate hazard lookup", "Extreme heat",
                  "Protected areas to check", "SME, 10 or more workers", "Art.55"):
            assert s in page, s
        user = c.get("/demo/case/green/user", follow_redirects=True)
        assert "Green loan report" in user.text
        assert "Climate hazard lookup" in c.get(f"/my/{loan.id}/report").text
        red = ready_case("red")[0]                 # individual: safeguards not asked
        c.get("/demo/case/red/user", follow_redirects=True)
        assert "Individuals and households are not asked" in c.get(f"/my/{red.id}/report").text


def test_wizard_submit_keeps_employees_and_supplier(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import db
    from app.main import app
    with TestClient(app) as c:
        page = c.get("/apply").text
        assert "shams-pv-grid" in page and "stEmployees" in page
        r = c.post("/submit", data={"borrower": "1", "borrower_type": "sme", "borrower_name": "Web Co", "amount_jod": "9000",
                                    "activity_id": "energy.solar_pv", "purpose_type": "asset", "employees": "12",
                                    "supplier_product": "shams-pv-grid", "a_technology": "Solar PV",
                                    "governorate": "Irbid Governorate"}, follow_redirects=False)
        lid = int(r.headers["location"].rsplit("/", 1)[1])
        loan = db.get(lid)[0]
        assert loan.answers["employees"] == "12" and loan.answers["supplier_product"] == "shams-pv-grid"
        r = c.post("/submit", data={"borrower": "1", "borrower_type": "individual", "borrower_name": "P", "amount_jod": "9000",
                                    "activity_id": "energy.solar_pv", "purpose_type": "asset", "employees": "3",
                                    "supplier_product": "masar-bev-new"}, follow_redirects=False)
        loan = db.get(int(r.headers["location"].rsplit("/", 1)[1]))[0]
        assert "employees" not in loan.answers and "supplier_product" not in loan.answers
