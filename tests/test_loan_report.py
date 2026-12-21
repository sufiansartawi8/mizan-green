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
        assert rep["hazard"] and rep["areas"] and rep["declaration"]["name"] and rep["eia"]["status"] == "cat4" and rep["depth"]["employees"] == 14
        c.get("/demo/case/green/bank", follow_redirects=True)
        page = c.get(f"/loan/{loan.id}/report").text
        for s in ("Green loan report", "On file from supplier", "Declared by borrower", "Environmental licence", "Rule: Solar PV: below 1 MW Category 4", "Mitigation required", "Protected and sensitive areas at the site",
                  "Evidence register", "before disbursement", "on completion", "Outstanding documents", "The three JNGT conditions for alignment", "Substantial contribution", "Template (3) line", "Ready", "Waiting", "Physical climate risk", "Extreme heat",
                  "Not rated for Jordan by ThinkHazard", "Supplier and borrower documents", "annex-5", "SME, 10 or more workers", "Art.55", "id=\"annex-1\""):
            assert s in page, s
        user = c.get("/demo/case/green/user", follow_redirects=True)
        assert "Green loan report" in user.text
        assert "Physical climate risk" in c.get(f"/my/{loan.id}/report").text
        # proof status per line, the Template 3 line, and the safeguards checklist on the bank file
        assert "The bank verifies the evidence" in page and "Not reportable yet" in page
        c.get("/demo/case/green/bank", follow_redirects=True)
        bank = c.get(f"/loan/{loan.id}").text
        assert "Safeguards documents" in bank and "From the supplier record" in bank
        c.post(f"/loan/{loan.id}/safeguards", data={"mss_bank-s-existing-kyc-record": "on"})
        assert "Held by the bank" in c.get(f"/loan/{loan.id}/report").text
        assert c.get("/demo/case/green/report", follow_redirects=True).url.path.endswith("/report")
        sup = c.get("/suppliers").text
        assert "Naseem Cooling Supplies (example)" in sup and "Qafila Electric Trucks (example)" in sup and "Yanbou Water Fixtures (example)" not in sup   # MVP: suppliers of the offered loan types only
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


def test_location_feeds_the_tools_and_questions_follow_the_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app.main import app, _start_page
    import json, re
    with TestClient(app) as c:
        j = c.get("/api/dnsh-tools", params={"governorate": "Zarqa Governorate"}).json()
        assert j["hazard"]["flagged"] and j["areas"]["here"] == ["Dahek Nature Reserve"]
        assert "climate_risk_screen" in j["hazard_fields"] and "sensitive_area" in j["area_fields"]
        assert c.get("/api/dnsh-tools").json()["hazard"] is None
        page = c.get("/start").text
        data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
        order = {"dnsh": 3, "mss": 4, None: 5}
        for a in data["activities"].values():
            if a["tier"] != "guided":
                continue
            stages = [order.get(q.get("kind"), 2) for q in a["inputs"]]
            assert stages == sorted(stages), a["name"]
        assert set(data["suppliers"]) >= {"energy.solar_pv", "transport.road_freight", "construction.new_buildings"}


def test_declaration_outstanding_and_eia(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import applications as apps, eia, evidence_sources as es
    from app.main import app
    # Regulation 69 of 2020 (2024 tables): PV <5 MW Cat.3, 5-20 MW Cat.2, >20 MW Cat.1; Aqaba outside (Art.3)
    assert eia.lookup("energy.solar_pv")["status"] == "size_needed"
    assert eia.lookup("energy.solar_pv", {"capacity_kwp": 10})["status"] == "cat4"
    assert eia.lookup("energy.solar_pv", {"capacity_kwp": 1000})["status"] == "cat3"
    assert eia.lookup("energy.solar_pv", {"capacity_kwp": 5000})["status"] == "cat2"
    assert eia.lookup("energy.solar_pv", {"capacity_kwp": 20001})["status"] == "cat1"
    assert eia.lookup("energy.solar_pv", {"capacity_kwp": 10}, "Aqaba Governorate")["status"] == "aqaba"
    assert "2005" not in eia.REF and "Art.25(a)" in eia.REF
    assert eia.lookup("transport.passenger_vehicles")["status"] == "not_listed" and eia.lookup("nope") is None
    with TestClient(app) as c:
        assert c.get("/api/dnsh-tools?governorate=Irbid%20Governorate&activity=energy.solar_pv").json()["eia"]["ref"]
        data = {"borrower": "1", "borrower_type": "sme", "borrower_name": "Decl Co", "amount_jod": "9000",
                "activity_id": "energy.solar_pv", "purpose_type": "asset", "employees": "12", "a_technology": "Solar PV",
                "a_climate_risk_screen": "yes", "a_sensitive_area": "No", "a_battery_waste_plan": "No battery financed", "governorate": "Irbid Governorate",
                "a_grid_permit": "yes", "a_safety_good_practice": "yes", "a_durable_components": "yes", "a_pv_end_of_life": "yes",
                "a_env_compliance": "yes", "a_mss_ok": "yes"}
        lid = int(c.post("/submit", data=data, follow_redirects=False).headers["location"].rsplit("/", 1)[1])
        loan = apps.files(lid)[0][0]
        act = load_activities()["energy.solar_pv"]
        assert es.DECLARATION_KEY not in loan.answers and es.undeclared(act, loan.answers)
        page = c.get(f"/my/{lid}").text
        assert "Confirm your answers" in page
        c.post(f"/my/{lid}/declare", data={"name": "Sami Owner", "declare": "1"})
        loan = apps.files(lid)[0][0]
        assert loan.answers[es.DECLARATION_KEY]["name"] == "Sami Owner" and not es.undeclared(act, loan.answers)
        assert "Declaration signed" in c.get(f"/my/{lid}").text
        rep = c.get(f"/my/{lid}/report").text
        assert "Declared by borrower" in rep and "Sami Owner" in rep
        assert "Whole loan, as stated by the borrower" in rep and "Not answered" not in rep
        # a declaration covers only the answer that was declared: change it and the line is open again
        loan.answers["climate_risk_screen"] = not loan.answers["climate_risk_screen"]
        assert "climate_risk_screen" in es.undeclared(act, loan.answers)
        lid2 = int(c.post("/submit", data={**data, "declare": "1"}, follow_redirects=False).headers["location"].rsplit("/", 1)[1])
        assert apps.files(lid2)[0][0].answers[es.DECLARATION_KEY]["name"] == "Decl Co"
