"""21 Dec round 2: location button, CBJ sector and sub-district, measures per finding, supplier directory."""
from fastapi.testclient import TestClient

from app import cbj, mitigation, features


def test_cbj_lists_match_the_annex_2_workbook():
    from openpyxl import load_workbook
    from app.main import GOVERNORATES
    ws = load_workbook("app/data/cbj_annex2_template.xlsx")["Physical  Risks"]
    rows = [ws.cell(r, 2).value.strip() for r in range(8, 59)]
    assert len(rows) == 51 and sum(len(v) for v in GOVERNORATES.values()) == 51
    heads = [str(ws.cell(7, c).value).strip().lower() for c in range(3, 16)]
    assert len(cbj.SECTORS) == 13 and heads[0].startswith("agriculture") and heads[-1] == "other"
    assert cbj.sector_for("individual", "transport.passenger_vehicles", None) == "Cars Financing"
    assert cbj.sector_for("individual", "energy.solar_pv", None) == "Personal Loans"
    assert cbj.sector_for("sme", "energy.solar_pv", "Industrial sector") == "Industrial sector"
    assert cbj.sector_for("sme", "energy.solar_pv", "Cars Financing") is None


def test_measures_follow_the_rulings():
    hz = {"rows": [{"code": "EH", "name": "Extreme heat", "level": "HIG", "title": "High"},
                   {"code": "LS", "name": "Landslide", "level": "HIG", "title": "High"}]}
    roof = mitigation.measures("energy.solar_pv", {"mounting": "On or adjacent to a building"}, hz, None, {"status": "cat4", "headline": "Category 4"})
    assert [r["card"] for r in roof["rows"]] == ["D3", "D16"] and roof["info"] == ["Landslide (High)"]
    ground = mitigation.measures("energy.solar_pv", {"mounting": "Ground-mounted"}, hz,
                                 {"findings": [{"code": "kba_inside", "box": "4-7", "text": "Inside a KBA"}]}, None)
    assert [r["card"] for r in ground["rows"]] == ["D3", "D5", "D9"]
    assert mitigation.measures("transport.passenger_vehicles", {}, hz, None, None)["rows"] == []


def test_supplier_directory_and_onboarding(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app.main import app
    from app import workspace as ws
    with TestClient(app) as c:
        page = c.get("/suppliers").text
        assert "Onboard your supplier" in page and "sales@shams.example" in page and "Services" in page
        assert c.post("/suppliers/join", data={"company": ""}, follow_redirects=False).headers["location"].endswith("join_err=1#join")
        r = c.post("/suppliers/join", data={"company": "Sun Co", "phone": "0790000000", "sells": ["Solar PV"], "by": "customer"},
                   follow_redirects=True)
        assert "We will contact the supplier" in r.text
        assert ws.get_setting("supplier_leads")[-1]["company"] == "Sun Co"
        apply = c.get("/apply").text
        assert "Use my location" in apply and "biz_sectors" in apply and "System size on the quotation" in apply
        assert "Confirmed lending by CBJ sector" in c.get("/dashboard").text


def test_equipment_only_job_skips_rubble_and_timber():
    """Ruling of 20 Dec 2026 (our reading of JNGT p.127): no building works, so no C&D waste or timber line."""
    import json
    from datetime import date
    from app.engine import screen
    from app.models import LoanRequest
    na = "Not applicable: equipment only, no building works"
    auto = [a for a in json.load(open("app/data/explain.json"))["auto"] if a["activity"] == "construction.ee_equipment"]
    assert {a["field"] for a in auto} >= {"cd_waste", "timber_70"} and all(a["set"] == na for a in auto if a["field"] in ("cd_waste", "timber_70"))
    loan = LoanRequest(bank_ref="T-1", borrower_name="x", borrower_type="sme", activity_id="construction.ee_equipment",
                       amount_jod=5000, granted_on=date.today(),
                       answers={"equipment_type": "Air-conditioner / heat pump / HVAC", "cd_waste": na, "timber_70": na})
    res = screen(loan)
    got = {r.field: r.passed for r in res.results}
    assert got["cd_waste"] is True and got["timber_70"] is True


def test_trucks_line_is_draft_business_only_and_its_ready_case_is_green(tmp_path, monkeypatch):
    """Suf, 21 Dec 2026: trucks and fleets as its own line, same workflow as EV, for businesses (JNGT Transport Act.3, pp.105-106)."""
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import features, main
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    assert "transport.road_freight" in main.DRAFT_ACTIVITIES and "transport.road_freight" in main.BUSINESS_ONLY
    with TestClient(main.app) as c:
        c.post("/demo/reset")
        assert "Trucks and fleets" in c.get("/").text
        assert '"business_only": ["transport.road_freight"]' in c.get("/apply").text
        loan, res, _ = ready_case("fleet")
        assert loan.borrower_type.value == "sme" and res.verdict.value == "green"
        page = c.get(f"/loan/{loan.id}/report").text
        assert "Qafila Electric Trucks (example)" in page and "Vehicle loans: the location findings are information only" in page


def test_factory_rooftop_solar_case_is_an_sme_green_with_no_eia_application(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import features, main
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    with TestClient(main.app) as c:
        c.post("/demo/reset")
        loan, res, _ = ready_case("factory")
        assert loan.borrower_type.value == "sme" and loan.answers["capacity_kwp"] == 250
        assert res.eligibility == "green" and res.dnsh == "yes" and res.safeguards == "yes"
        assert "Category 4" in c.get(f"/loan/{loan.id}/report").text


def test_sme_sub_sector_comes_from_cbj_rows_and_shows_on_report_and_dashboard(tmp_path, monkeypatch):
    """Suf, 21 Dec 2026: SMEs pick their CBJ sector and sub-sector (Annex 2, Template 1 columns A and B)."""
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import features, main
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    page = None
    with TestClient(main.app) as c:
        c.post("/demo/reset")
        assert "function stBizSection" in c.get("/apply").text
        loan, _, _ = ready_case("factory")
        assert (loan.cbj_sector, loan.cbj_section) == ("Industrial sector", "Plastic Products")
        page = c.get(f"/loan/{loan.id}/report").text
        assert "Plastic Products" in page
    # a sub-row that is not under the chosen sector is dropped
    assert not any(x["sector"] == "Industrial sector" and x["section"] == "Air Transport" for x in main.CBJ_SECTIONS)


def test_portfolio_prescreen_page_shows_five_groups_and_no_real_lender(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import features, main
    monkeypatch.setattr(features, "MVP", True)
    with TestClient(main.app) as c:
        page = c.get("/portfolio-screen").text
        for s in ("Likely Green", "Needs evidence", "Likely Red", "Not in the JNGT", "Cannot screen", "Coming soon",
                  "JNGT FAQs 3.8, p.9", "Loans to send for evidence", "Illustrative figures, not a real portfolio"):
            assert s in page, s
        assert "JLGC" not in page and "Loan Guarantee" not in page
    ex = main.PORTFOLIO_EXAMPLE
    assert sum(b["loans"] for b in ex["buckets"]) == ex["loans"]
    assert sum(b["balance_jod"] for b in ex["buckets"]) == ex["balance_jod"]


def test_factory_motors_and_drives_screen_green_under_energy_saving_equipment(tmp_path, monkeypatch):
    """Suf, 21 Dec 2026: motors and drives under Construction Act.4 (pp.126-127), Ishara's reading; IE class from the datasheet."""
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import features, main
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    with TestClient(main.app) as c:
        c.post("/demo/reset")
        loan, res, _ = ready_case("motors")
        assert loan.activity_id == "construction.ee_equipment" and (loan.cbj_sector, loan.cbj_section) == ("Industrial sector", "Food and beverage")
        assert res.eligibility == "green" and res.dnsh == "yes"
        page = c.get(f"/loan/{loan.id}/report").text
        assert "Harakeh Motors and Drives (example)" in page and "IE4 or IE5" in page
        lower = {**loan.answers, "label_class": "No proof"}
        from app.engine import screen
        loan.answers = lower
        assert screen(loan).verdict.value != "green"


def test_report_is_a_one_page_summary_with_annexes_a_to_g_in_either_language(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import ready_case
    from app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        loan, _, _ = ready_case("wait")
        en = c.get(f"/loan/{loan.id}/report").text
        for s in ("Green Loan Compliance Summary", "verdit", "The three JNGT conditions", "What is missing", "Next steps for the bank",
                  ">Annex A<", ">Annex D<", ">Annex G<", "Evidence register", "Method and sources"):
            assert s in en, s
        assert "Bank's existing KYC" not in en.split("Next steps for the bank")[0]    # the bank's own file is not "missing"
        ar = c.get(f"/loan/{loan.id}/report?lang=ar").text
        assert 'dir="rtl"' in ar and "ملخص امتثال القرض الأخضر" in ar and "بانتظار المستندات" in ar
        assert 'dir="ltr"' in c.get(f"/loan/{loan.id}/report").text          # the query does not stick
