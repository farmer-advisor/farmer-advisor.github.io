"""National-source routes. Sample mode must stay offline; live mode is tested with fixture-backed connectors."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import datasource
import main
import national
from data_sources.fi import ruokavirasto, traficom

sys.path.insert(0, str(Path(__file__).parents[1] / "engine/data_sources/tests"))
from test_fi_national import FakeTransport, load  # noqa: E402

client = TestClient(main.app)


@pytest.fixture
def live(monkeypatch):
    previous = datasource.current()
    datasource.use(datasource.LiveSource())
    monkeypatch.setattr(national, "_connectors", {
        "ruokavirasto": ruokavirasto.RuokavirastoConnector(
            transport=FakeTransport(get={"geoserver/wfs": load("ruokavirasto_gsaa.json")})),
        "traficom": traficom.TraficomConnector(
            transport=FakeTransport(get={"uas-reservations": load("traficom_uas_zones.json")})),
    })
    yield
    datasource.use(previous)


@pytest.mark.parametrize("path", ["/api/explorer/parcel", "/api/explorer/drone-zones", "/api/explorer/hydrology"])
def test_sample_mode_never_calls_providers(path):
    r = client.get(path, params={"lat": 64.81, "lon": 25.41}).json()
    assert r["status"] == "sample_mode" and r["warnings"][0]["code"] == "sample_mode"


def test_out_of_coverage():
    assert client.get("/api/explorer/parcel", params={"lat": 59.33, "lon": 18.07}).json()["status"] == "out_of_coverage"


def test_parcel_live(live):
    r = client.get("/api/explorer/parcel", params={"lat": 64.81, "lon": 25.41, "year": 2025}).json()
    assert r["status"] == "ok", r
    assert r["data"]["cropNameFi"] == "Rehuohra" and r["data"]["boundary"]["type"] == "Polygon"
    assert r["provenance"][0]["source"] == "Ruokavirasto"


def test_drone_zones_live(live):
    r = client.get("/api/explorer/drone-zones", params={"lat": 65.0, "lon": 25.35, "heightM": 100}).json()
    assert r["status"] == "ok" and r["data"]["maxSeverity"] == 2


def test_bad_region_is_a_clear_error(live):
    r = client.get("/api/explorer/regional-yields", params={"region": "Atlantis"}).json()
    assert r["status"] == "error" and "unknown region" in r["errors"][0]["message"]
