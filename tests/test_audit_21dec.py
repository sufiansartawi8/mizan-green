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
        assert "criteria still need evidence" in rep and "Rule text" in rep
        assert "Trucks and fleets" in c.get("/suppliers").text and ">transport.road_freight<" not in c.get("/suppliers").text
