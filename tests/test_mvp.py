"""The MVP demo path: extras are hidden behind "Coming soon", nothing is deleted."""
from fastapi.testclient import TestClient

from app import features


def test_mvp_hides_extras_and_keeps_the_main_path(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app import db
    from app.main import app
    with TestClient(app) as c:
        home = c.get("/").text
        assert "Select what you finance" in home and "Export CBJ Template 3" in home and "Coming soon" in home
        files = {l.bank_ref: l.id for l, _, _ in db.all_files()}
        page = c.get(f"/loan/{files['DEMO-01']}").text
        assert "Green eligibility" in page and "Do no significant harm" in page and "Documents" in page
        for gone in ("Second sign-off</h2>", "Split this loan into lines", 'id="asset"', "Save and send to credit risk"):
            assert gone not in page, gone
        assert "Coming soon" in page and "Second sign-off by credit risk" in page
        assert "Same asset, already financed?" not in c.get(f"/loan/{files['DEMO-04']}").text
        admin = c.get("/admin").text
        assert "Lead generation" in admin and "Bank system integration (API)" in admin and "Both" in admin
        assert "Loan system to connect" not in admin and "POST http" not in admin
        # one key: once every document is verified the green result is confirmed and counts
        assert "Confirmed Green" in page and "awaiting sign-off" not in page
        assert c.get("/report/template3.xlsx").status_code == 200
        assert "Awaiting sign-off" not in c.get("/officer").text
        assert c.get("/workflow/bank").status_code == 200 and c.get("/workflow/sme").status_code == 200
        assert "Credit risk signs off the green result" not in c.get("/workflow/bank").text


def test_mvp_borrower_sends_to_one_bank(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app.demo import EV_OK
    from app.main import app
    with TestClient(app) as c:
        data = {"borrower": "1", "borrower_name": "One Bank SME", "borrower_type": "sme", "amount_jod": "20000",
                "purpose_type": "asset", "activity_id": "transport.passenger_vehicles"}
        data |= {"a_" + k: ("yes" if v is True else v) for k, v in EV_OK.items()}
        r = c.post("/submit", data=data, follow_redirects=True)
        assert "Send to your bank" in r.text and 'type="radio" name="bank"' in r.text
        assert "Compare offers and choose your banks" not in r.text


def test_mvp_report_opens_filled_and_large_company_is_coming_soon(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    monkeypatch.setenv("DEMO_BOOK", "1")
    from app import db
    from app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")                     # fresh demo book, whatever an earlier test left behind
        page = c.get("/report").text
        assert "What fills this report" in page and "From your core banking export" in page
        assert "250,000,000" in page and "Example value for the demo." in page
        assert "B11" in page                      # the example Section 2 holding fills rows 11-12
        assert any(l.outstanding_jod is not None for l, _, _ in db.all_files())
        # a figure the bank types in replaces the example
        own = c.get("/report?total=1000000&assets=2000000").text
        assert "Example value for the demo." not in own and "1,000,000" in own
        assert "soon: D.mvp" in c.get("/apply").text and '"mvp": true' in c.get("/apply").text


def test_track_by_mobile_number_or_reference_always_needs_the_code(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app import db
    from app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        loan, _, meta = next(f for f in db.all_files() if f[2].get("sme_code") and f[2].get("app"))
        db.update_meta(loan.id, sme_contact="079 555 0101")
        code = meta["sme_code"]
        for who in (loan.bank_ref, "0795550101", "+962 79 555 0101"):
            c.cookies.clear()
            step2 = c.post("/track", data={"who": who})
            assert "One-time code" in step2.text and "/my/" not in str(step2.url)      # no way in without the code
            assert "not right" in c.post("/track", data={"who": who, "code": "000000"}).text
            assert "/my/" in str(c.post("/track", data={"who": who, "code": code}, follow_redirects=True).url)
        assert "could not find" in c.post("/track", data={"who": "0790000000"}).text


def test_ready_cases_open_on_both_sides_with_the_four_results(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app import db
    from app.demo import ready_case
    from app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        assert "Ready examples" in c.get("/").text
        want = {"green": "green", "amber": "amber", "red": "red", "evidence": "insufficient_information"}
        for key, verdict in want.items():
            assert ready_case(key)[1].verdict.value == verdict
            user = c.get(f"/demo/case/{key}/user", follow_redirects=True)
            assert user.status_code == 200 and "/my/" in str(user.url)
            bank = c.get(f"/demo/case/{key}/bank", follow_redirects=True)
            assert bank.status_code == 200 and "/loan/" in str(bank.url)
        # the text does not decide a used electric car: never shown as provisional green
        page = c.get("/demo/case/evidence/bank", follow_redirects=True).text
        assert "Requiring further evidence" in page and "Provisional Green" not in page
        assert not any(l.borrower_type.value == "corporate" for l, _, _ in db.all_files())
