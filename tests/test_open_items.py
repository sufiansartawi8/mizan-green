"""Sunset dates, duplicate assets, split-loan score, answers recorded from documents."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import duplicates
from app.demo import EV_OK, RETRO_AMBER, SOLAR_OK
from app.engine import SUNSET_ID, screen
from app.models import LoanLine, LoanRequest


def retro(granted, **answers):
    return LoanRequest(bank_ref="R", borrower_name="Clinic", borrower_type="sme", amount_jod=50000,
                       activity_id="construction.building_retrofit", granted_on=granted,
                       answers={**RETRO_AMBER, **answers})


def test_amber_is_open_until_the_end_of_the_sunset_year():
    res = screen(retro(date(2035, 12, 31)))
    assert res.verdict.value == "amber" and res.eligibility == "amber" and res.amber_until == 2035
    assert all(r.criterion_id != SUNSET_ID for r in res.results)


def test_amber_is_red_after_the_sunset_year():
    res = screen(retro(date(2036, 1, 1)))
    assert res.verdict.value == "red" and res.eligibility == "red" and res.green_score == 0
    stop = next(r for r in res.results if r.criterion_id == SUNSET_ID)
    assert "2035" in stop.message and "p.124" in stop.source_ref and stop.status.value == "verified"


def test_green_is_not_touched_by_the_sunset():
    res = screen(retro(date(2040, 1, 1), certification="LEED Gold or Platinum",
                       reduction_20="Not needed: Green certification achieved",
                       reduction_method="Not needed: Green certification achieved"))
    assert res.verdict.value == "green" and res.amber_until is None


def test_new_building_amber_closes_after_2030():
    from app.engine import load_activities
    act = load_activities()["construction.new_buildings"]
    assert act.amber_sunset_year == 2030
    base = {f.key: True for f in act.inputs if f.type == "boolean"}
    answers = {**base, "certification": "LEED Silver", "water_fixtures": "No water appliances",
               "brownfield": "No, not a potentially contaminated site",
               "cd_waste": "At least 40% by weight reused or recycled",
               "timber_70": "At least 70% recycled/reused or FSC/PEFC certified"}
    mk = lambda d: screen(LoanRequest(bank_ref="N", borrower_name="Dev Co", borrower_type="sme", amount_jod=1,
                                      activity_id=act.id, granted_on=d, answers=answers))
    assert mk(date(2030, 6, 1)).verdict.value == "amber"
    assert mk(date(2031, 1, 1)).verdict.value == "red"


def test_split_loan_score_uses_every_line_by_amount():
    loan = LoanRequest(bank_ref="S", borrower_name="Bakery", borrower_type="sme", activity_id="energy.solar_pv",
                       amount_jod=60000, answers=SOLAR_OK,
                       lines=[LoanLine(label="New oven", amount_jod=22000, purpose_type="general")])
    res = screen(loan)
    assert res.green_score == 100 and res.facility_score == round(100 * 38000 / 60000) == res.loan_score
    loan.lines.append(LoanLine(label="Car", amount_jod=10000, activity_id="transport.passenger_vehicles",
                               answers={**EV_OK, "type_approved": None}))
    assert screen(loan).loan_score is None          # one line still unanswered: no score
    single = screen(LoanRequest(bank_ref="1", borrower_name="x", borrower_type="sme", amount_jod=1,
                                activity_id="energy.solar_pv", answers=SOLAR_OK))
    assert single.facility_score is None and single.loan_score == 100


def _f(i, bank="demo-bank", **kw):
    base = dict(id=i, bank_ref=f"F{i}", borrower_name="Lina H.", borrower_type="individual", amount_jod=26000,
                activity_id="transport.passenger_vehicles", answers=EV_OK)
    meta = {"bank": bank, **kw.pop("meta", {})}
    return LoanRequest(**{**base, **kw}), None, meta


def test_duplicate_asset_levels():
    a = _f(1, asset_id="VIN abc-123")
    files = [a, _f(2, asset_id="vinABC123", borrower_name="Someone else", amount_jod=9),
             _f(3), _f(4, bank="juniper-bank", asset_id="VIN abc-123"),
             _f(5, asset_id="VIN abc-123", meta={"ticket": "rejected"})]
    found = duplicates.find(a[0], a[2], files)
    assert [(d["id"], d["level"]) for d in found] == [(2, "same"), (3, "possible")]
    assert duplicates.blocking(found) and not duplicates.blocking(found[1:])


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_BOOK", "0")
    from app import db
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    from app.main import app
    with TestClient(app) as c:
        yield c


def _id(ref):
    from app import db
    return next(l.id for l, _ in db.all_loans() if l.bank_ref.endswith(ref))


def test_same_identifier_blocks_the_second_signoff(client):
    from app import db
    from app.main import _state
    lid = _id("-104")
    page = client.get(f"/loan/{lid}").text
    assert "Same asset, already financed?" in page and "DEMO-04" in page
    loan, res = db.get(lid)
    ticks = {f"doc_{d.key}": "on" for d in _state(lid, res).docs}
    qs = {"q_mss_ok": "yes"} if "q_mss_ok" in page else {}
    client.post(f"/loan/{lid}/checks", data={**ticks, **qs, "action": "save"})
    assert _state(lid, db.get(lid)[1]).status == "verified"
    sami = next(u for u in __import__("app.workspace", fromlist=["x"]).users("demo-bank") if u["role"] == "credit")
    r = client.post(f"/loan/{lid}/signoff?user={sami['id']}", data={"action": "sign"}, follow_redirects=False)
    assert "sign_err=dup" in r.headers["location"]
    client.post(f"/loan/{lid}/asset", data={"asset_id": "VIN OTHER"})
    r = client.post(f"/loan/{lid}/signoff?user={sami['id']}", data={"action": "sign"}, follow_redirects=False)
    assert "sign_err" not in r.headers["location"]
    assert _state(lid, db.get(lid)[1]).status == "confirmed"


def test_ticked_document_with_recorded_answer_settles_an_open_question(client):
    from app import db
    from app.main import _state
    lid = _id("-101")                      # solar file: grid approval and safeguards left open
    loan, res = db.get(lid)
    assert res.verdict.value == "insufficient_information"
    page = client.get(f"/loan/{lid}").text
    assert 'name="q_grid_permit"' in page and 'name="q_mss_ok"' in page
    ticks = {f"doc_{d.key}": "on" for d in _state(lid, res).docs}
    client.post(f"/loan/{lid}/checks", data={"q_grid_permit": "yes", "action": "save"})   # answer, document not ticked
    assert db.get(lid)[0].answers["grid_permit"] is None
    client.post(f"/loan/{lid}/checks", data={**ticks, "action": "save"})          # ticks alone settle nothing
    assert _state(lid, db.get(lid)[1]).status == "provisional"
    client.post(f"/loan/{lid}/checks", data={**ticks, "q_grid_permit": "yes", "q_mss_ok": "yes", "action": "save"})
    loan, res = db.get(lid)
    assert res.verdict.value == "green" and loan.answers["grid_permit"] is True
    assert _state(lid, res).status == "verified"
    meta = db.get_meta(lid)
    assert set(meta["settled"]) == {"grid_permit", "mss_ok"} and meta["settled"]["mss_ok"]["by"]


def test_preview_and_api_label(client):
    r = client.post("/api/preview", json={"activity_id": "transport.passenger_vehicles", "borrower_type": "individual",
                                          "answers": {"powertrain": "Hybrid (HEV)"}})
    j = r.json()
    assert j["rows"][0]["value"] == "Red" and "p.101" in j["stop"]["source"]
    assert client.post("/api/preview", json={"activity_id": "nope"}).status_code == 422
    assert "After shortlisting" in client.get("/admin").text
    assert client.post("/api/screen", json={"bank_ref": "x", "borrower_name": "y", "borrower_type": "sme",
                                            "activity_id": "energy.solar_pv", "amount_jod": 1}).status_code == 200


def test_manufacturing_amber_closes_after_2040():
    from app.engine import load_activities
    for aid in ("cat.manufacturing.a1", "cat.manufacturing.a2", "cat.manufacturing.a3", "cat.manufacturing.a4"):
        act = load_activities()[aid]
        assert act.amber_sunset_year == 2040 and "printed p" in act.amber_sunset_ref
        mk = lambda d: screen(LoanRequest(bank_ref="M", borrower_name="Plant", borrower_type="sme", amount_jod=1,
                                          activity_id=aid, granted_on=d,
                                          answers={"sc_outcome": "Meets the Amber criteria", "dnsh_ok": True, "mss_ok": True}))
        assert mk(date(2040, 12, 31)).verdict.value == "amber" and mk(date(2041, 1, 1)).verdict.value == "red"


def test_loan_system_files_and_bank_view_by_connection(client):
    from app import db
    body = {"bank_ref": "LOS-1", "borrower_name": "Cold Store", "borrower_type": "sme",
            "activity_id": "energy.solar_pv", "amount_jod": 50000, "answers": {**SOLAR_OK, "mss_ok": None}}
    n = len(db.all_loans())
    assert client.post("/api/screen", json=body).status_code == 200 and len(db.all_loans()) == n     # default: nothing saved
    assert client.post("/api/screen?save=true&bank=nope", json=body).status_code == 422
    client.post("/api/screen?save=true&bank=demo-bank", json=body)
    client.post("/api/screen?save=true&bank=demo-bank", json={**body, "amount_jod": 60000})          # same reference: updated
    assert len(db.all_loans()) == n + 1
    lid = _id("LOS-1")
    assert db.get(lid)[0].amount_jod == 60000 and db.get_meta(lid)["channel"] == "api"
    page = client.get(f"/loan/{lid}").text
    assert "Credit decision" in page and f'action="/loan/{lid}/ticket"' not in page
    assert "Tickets" in client.get("/officer").text
    client.post("/admin", data={"what": "integration", "integration": "api", "loan_system": "Appian"})
    page = client.get("/officer").text
    assert "Screened loans" in page and "To verify" in page and "Add a walk-in application" not in page
    assert "Loans to verify" in client.get("/dashboard").text
    client.post("/admin", data={"what": "api_example"})
    assert len(db.all_loans()) == n + 2


def test_every_question_has_a_plain_explanation():
    """Users side: each question asked has plain wording and a reason; 'does not apply' hints and
    skipped questions only ever use an answer the rule file itself provides."""
    import json
    from pathlib import Path
    from app.engine import asked, load_activities
    from app.main import explain, rule_ref
    acts = load_activities()
    data = json.loads((Path(__file__).parent.parent / "app" / "data" / "explain.json").read_text(encoding="utf-8"))
    for a in acts.values():
        for f in asked(a):
            for lang in ("en", "ar"):
                x = explain(a.id, f.key, lang)
                assert x["q"] and x["why"], (a.id, f.key, lang)
            if x["na_opt"] and a.tier == "guided":
                assert any(o.startswith(x["na_opt"]) for o in f.options or []), (a.id, f.key)
            if a.tier == "guided" and any(c.field == f.key for c in a.criteria):
                assert rule_ref(a, f.key).get("ref"), (a.id, f.key)
    for x in data["auto"]:
        field = next(f for f in acts[x["activity"]].inputs if f.key == x["field"])
        assert x["set"] in field.options and x["because"].startswith("Not applicable because")
    text = json.dumps(data)
    assert "EIB" not in text and "ECO interpretation" not in text


def test_users_wizard_has_three_steps_and_categories(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        w = c.get("/apply").text
        assert "Select what you finance" in w and "Answer the questions" in w and "Your result" in w
        assert '"guided": ["energy.solar_pv"' in w and '"auto": [' in w and "corporate_extra" not in w
