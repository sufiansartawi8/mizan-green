"""Location screen: findings from mapped layers at a map pin. Layers here are made up for the test."""
import json

import pytest
from fastapi.testclient import TestClient

from app import location_screen as L

SQUARE = [[36.0, 31.0], [36.1, 31.0], [36.1, 31.1], [36.0, 31.1], [36.0, 31.0]]
BIG = [[35.0, 30.0], [37.0, 30.0], [37.0, 32.0], [35.0, 32.0], [35.0, 30.0]]


@pytest.fixture
def layers(tmp_path, monkeypatch):
    (tmp_path / "kba.json").write_text(json.dumps({"title": "test areas", "features": [{"properties": {"name": "Test area"}, "polygons": [[SQUARE]]}]}))
    (tmp_path / "gw_basins.json").write_text(json.dumps({"title": "test basins", "features": [{"properties": {"name": "Test basin"}, "polygons": [[BIG]]}]}))
    rows = ["1" * 10 for _ in range(10)]
    rows[0] = "5" + "1" * 9
    (tmp_path / "gw_vulnerability.json").write_text(json.dumps({"title": "test grid", "classes": {"0": "Not mapped", "1": "Very low", "2": "Low", "3": "Moderate", "4": "High", "5": "Very high"},
                                                               "lon0": 36.0, "lat1": 31.1, "step": 0.01, "rows": rows}))
    monkeypatch.setenv("ISHARA_LAYERS_DIR", str(tmp_path))
    return tmp_path


def test_inside_near_and_far(layers):
    inside = L.screen(31.05, 36.05)
    assert [f["code"] for f in inside["findings"] if f["box"] == "4-7"] == ["kba_inside"]
    assert inside["groundwater_basin"]["name"] == "Test basin"
    near = L.screen(31.05, 36.12)  # about 1.9 km east of the square
    assert near["biodiversity"]["inside"] == [] and near["biodiversity"]["near"][0]["name"] == "Test area"
    assert 1.5 < near["biodiversity"]["near"][0]["km"] < 2.3
    far = L.screen(31.5, 36.5)
    assert far["biodiversity"] == {**far["biodiversity"], "inside": [], "near": []}
    assert not [f for f in far["findings"] if f["box"] == "4-7"]
    assert L.screen(40.0, 10.0)["groundwater_basin"]["name"] is None


def test_grid_reports_the_cell_and_the_worst_class_nearby(layers):
    r = L.screen(31.075, 36.035)["groundwater_vulnerability"]  # about 3.5 km from the one very-high cell
    assert r["here"] == "Very low" and r["worst_nearby"] == "Very high"
    assert "gw_vulnerability_very_high" in [f["code"] for f in L.screen(31.075, 36.035)["findings"]]
    assert L.screen(31.005, 36.095)["groundwater_vulnerability"]["worst_nearby"] == "Very low"


def test_missing_layers_are_reported_not_guessed(tmp_path, monkeypatch):
    monkeypatch.setenv("ISHARA_LAYERS_DIR", str(tmp_path))
    r = L.screen(31.95, 35.93)
    assert r["findings"] == []
    assert r["biodiversity"] == {"loaded": False} and r["groundwater_basin"] == {"loaded": False}
    assert r["groundwater_vulnerability"] == {"loaded": False}


def test_endpoint(layers):
    from app.main import app
    r = TestClient(app).get("/api/location-screen", params={"lat": 31.05, "lon": 36.05})
    assert r.status_code == 200 and r.json()["findings"][0]["code"] == "kba_inside"


def test_layer_from_private_variables_in_parts(tmp_path, monkeypatch):
    import base64, gzip
    text = base64.b64encode(gzip.compress(json.dumps({"title": "t", "features": [{"properties": {"name": "Var area"}, "polygons": [[SQUARE]]}]}).encode())).decode()
    monkeypatch.setenv("ISHARA_LAYERS_DIR", str(tmp_path / "none"))
    monkeypatch.setenv("ISHARA_LAYER_KBA", text[:40])
    monkeypatch.setenv("ISHARA_LAYER_KBA_2", text[40:])
    L._load.cache_clear()
    assert L.screen(31.05, 36.05)["biodiversity"]["inside"][0]["name"] == "Var area"
    L._load.cache_clear()


def test_layer_upload_needs_the_token_and_a_real_layer(tmp_path, monkeypatch):
    from app.main import app
    c = TestClient(app)
    monkeypatch.setenv("ISHARA_LAYERS_DIR", str(tmp_path))
    body = json.dumps({"title": "t", "features": [{"properties": {"name": "Sent area"}, "polygons": [[SQUARE]]}]})
    assert c.put("/api/admin/layers/kba.json", content=body).status_code == 404            # switched off
    monkeypatch.setenv("ISHARA_ADMIN_TOKEN", "secret")
    assert c.put("/api/admin/layers/kba.json", content=body).status_code == 404            # no token
    assert c.put("/api/admin/layers/kba.json", content=body, headers={"x-admin-token": "wrong"}).status_code == 404
    ok = {"x-admin-token": "secret"}
    assert c.put("/api/admin/layers/other.json", content=body, headers=ok).status_code == 400
    assert c.put("/api/admin/layers/kba.json", content="[1]", headers=ok).status_code == 400
    r = c.put("/api/admin/layers/kba.json", content=body, headers=ok)
    assert r.status_code == 200 and r.json()["loaded"] == ["kba.json"]
    assert L.screen(31.05, 36.05)["biodiversity"]["inside"][0]["name"] == "Sent area"
    L._load.cache_clear()


def test_world_heritage_point_layer(tmp_path, monkeypatch):
    import json
    from app import location_screen as ls
    monkeypatch.setenv("ISHARA_LAYERS_DIR", str(tmp_path))
    (tmp_path / "whc.json").write_text(json.dumps({"title": "t", "features": [
        {"properties": {"name": "Site A", "radius_km": 2.0}, "point": [35.0, 31.0]}]}))
    ls._load.cache_clear()
    assert ls.screen(31.0, 35.01)["findings"][0]["code"] == "whc_within"
    assert ls.screen(31.0, 35.06)["findings"][0]["code"] == "whc_near"
    r = ls.screen(31.0, 35.2)
    assert not [f for f in r["findings"] if f["code"].startswith("whc")]
    assert r["heritage"]["within"] == [] and r["heritage"]["near"] == []
    ls._load.cache_clear()
