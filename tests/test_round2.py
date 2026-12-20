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
