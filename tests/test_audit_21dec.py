"""21 Dec 2026 audit: every seeded file's memo and report open, and the report says when evidence is still due."""
from fastapi.testclient import TestClient

from app import features


def test_every_memo_and_report_opens(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app import db
    from app.main import app
    with TestClient(app) as c:
        for key in ("green", "ev", "wait", "fleet", "factory", "amber", "red", "evidence"):
            assert c.get(f"/demo/case/{key}/user").status_code == 200, key
        for loan, _, _ in db.all_files():
            assert c.get(f"/loan/{loan.id}/memo").status_code == 200, loan.bank_ref
            assert c.get(f"/loan/{loan.id}/report").status_code == 200, loan.bank_ref
        rep = c.get("/demo/case/green/myreport").text
        assert "awaiting documents" in rep and "What is missing" in rep and "Next steps for the bank" in rep
        assert "Trucks and fleets" in c.get("/suppliers").text and ">transport.road_freight<" not in c.get("/suppliers").text


def test_report_shows_impact_estimate_and_eia_rule(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(features, "MVP", True)
    from app.main import app
    with TestClient(app) as c:
        rep = c.get("/demo/case/green/myreport").text
        assert "Estimated impact" in rep and "Annex E" in rep and "tCO2e" in rep and "kWh per kWp on the quotation" in rep
        assert "This report applies the 1 MW rule" in rep and "Ask the installer" not in rep
        ev = c.get("/demo/case/ev/myreport").text
        assert "km a year" in ev and "0.8-1.3" in ev and "Not found" in ev      # electric car: range from the stated distance, world-average factors
