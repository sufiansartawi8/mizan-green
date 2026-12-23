"""Three separate results, questions by borrower type, one use-of-proceeds question, integration mode."""
from fastapi.testclient import TestClient

from app.engine import asked, load_activities, scoped, screen
from app.models import LoanRequest

EV = dict(vehicle_category="M1 passenger car", powertrain="Battery electric (BEV)", condition="New",
          type_approved=True, battery_eol=True, climate_risk_screen=True, env_compliance=True, mss_ok=True)


def mk(btype="sme", activity="transport.passenger_vehicles", **answers):
    return LoanRequest(bank_ref="T", borrower_name="x", borrower_type=btype, activity_id=activity,
                       amount_jod=1000, answers=answers)


def test_three_results_are_separate():
    r = screen(mk(**EV))
    assert (r.eligibility, r.dnsh, r.safeguards, r.verdict.value) == ("green", "yes", "yes", "green")
    r = screen(mk(**{**EV, "battery_eol": False}))          # asset is green, but harm test fails
    assert (r.eligibility, r.dnsh, r.safeguards, r.verdict.value) == ("green", "no", "yes", "red")
    r = screen(mk(**{**EV, "mss_ok": False}))
    assert (r.eligibility, r.dnsh, r.safeguards, r.verdict.value) == ("green", "yes", "no", "red")
    r = screen(mk(**{**EV, "powertrain": "Hybrid (HEV)", "mss_ok": None}))
    assert (r.eligibility, r.dnsh, r.safeguards) == ("red", "yes", "open")
    r = screen(LoanRequest(bank_ref="G", borrower_name="x", borrower_type="sme", purpose_type="general", amount_jod=1))
    assert (r.eligibility, r.dnsh, r.safeguards) == ("out_of_scope", "na", "na")


def test_amber_is_an_eligibility_result_only():
    ok = {f.key: None for f in load_activities()["construction.new_buildings"].inputs}
    ok |= dict(certification="Jordanian EPC B (RSS)", third_party=True, water_fixtures="No water appliances",
               hazardous_ok=True, brownfield="No, not a potentially contaminated site",
               cd_waste="At least 40% by weight reused or recycled", climate_risk_screen=True, site_ok=True,
               timber_70="At least 70% recycled/reused or FSC/PEFC certified", env_compliance=True, mss_ok=True)
    r = screen(mk(activity="construction.new_buildings", **ok))
    assert (r.eligibility, r.dnsh, r.safeguards, r.verdict.value) == ("amber", "yes", "yes", "amber")


def test_every_borrower_is_asked_the_same_questions():
    """Strict text (15 Dec 2026): the green and DNSH questions are the same for individuals, SMEs and
    large companies. 17 Dec 2026: individuals skip minimum social safeguards (Sufyan's decision;
    JNGT Box 4-1, printed p.17 applies them at enterprise level)."""
    keys = lambda b: [f.key for f in scoped("transport.passenger_vehicles", b).inputs]
    assert keys("sme") == keys("corporate")
    assert [k for k in keys("sme") if k != "mss_ok"] == keys("individual")
    assert {"climate_risk_screen", "env_compliance"} <= set(keys("individual"))
    r = screen(mk("individual", **{**EV, "mss_ok": None}))
    assert r.safeguards == "na" and r.verdict.value == "green"
    r = screen(mk("sme", **{**EV, "mss_ok": None}))
    assert r.safeguards == "open" and r.verdict.value == "insufficient_information"
    r = screen(mk("corporate", **{**EV, "env_compliance": False}))
    assert (r.eligibility, r.dnsh) == ("green", "no")


def test_text_that_does_not_decide_gives_further_evidence():
    used = screen(mk(**{**EV, "condition": "Used"}))                       # JNGT FAQs 3.8, p.9
    assert used.verdict.value == "insufficient_information"
    hybrid = screen(mk(**{**EV, "powertrain": "Hybrid (HEV)"}))            # JNGT printed p.101
    assert hybrid.verdict.value == "red"


def test_whole_loan_question_asked_once():
    for a in load_activities().values():
        assert not [f.key for f in asked(a) if f.key.startswith("proceeds_to_")]
    assert screen(mk(**EV)).verdict.value == "green"                     # not answered = met
    assert screen(mk(**EV, proceeds_to_vehicle=False)).verdict.value == "red"   # an explicit No still fails


def test_pages_and_integration_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app.main import app
    with TestClient(app) as c:
        w = c.get("/start").text
        assert '"key": "proceeds_to_' not in w
        page = c.get("/loan/5").text
        assert "Green technical criteria" in page and "Do No Significant Harm (DNSH)" in page and "Minimum Social Safeguards (MSS)" in page
        assert "Green technical criteria" in c.get("/loan/5/memo").text
        api = c.post("/api/screen", json={"bank_ref": "A", "borrower_name": "x", "borrower_type": "sme",
                                          "activity_id": "transport.passenger_vehicles", "amount_jod": 5,
                                          "answers": EV}).json()
        assert (api["eligibility"], api["dnsh"], api["safeguards"]) == ("green", "yes", "yes")
        from app.main import matching_offers
        n = len(matching_offers("energy.solar_pv"))
        assert "How this bank connects" in c.get("/admin").text
        c.post("/admin", data={"what": "integration", "integration": "api", "loan_system": "Appian"})
        admin = c.get("/admin").text
        assert "POST http" in admin and 'value="Appian" selected' in admin
        assert len(matching_offers("energy.solar_pv")) == n - 1          # API-only bank takes no leads
        c.post("/admin", data={"what": "integration", "integration": "both", "loan_system": "Appian"})
        assert len(matching_offers("energy.solar_pv")) == n
