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
