"""Routes of the unified data layer, in sample mode (offline) and live mode with stand-in providers."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

import datasource
import main
from data_sources.fi.http import ProviderError
from data_sources.hub import Capability, Payload, Tier

client = TestClient(main.app)
Q = {"lat": 60.81, "lon": 23.49}


def test_catalogue_and_health():
    cat = client.get("/api/data/sources").json()
    assert cat["mode"] == "sample"
    weather = next(v for v in cat["variables"] if v["variable"] == "weather.daily")
    assert weather["sources"][0]["provider"] == "fmi" and weather["sources"][0]["tier"] == "national"
    health = client.get("/api/data/health").json()
    assert health["providers"]["fmi"]["state"] == "off" and health["providers"]["sample"]["tier"] == "sample"


def test_generic_variable_route():
    r = client.get("/api/data/weather.daily", params={**Q, "start": "2026-06-01", "end": "2026-06-03"}).json()
    assert r["status"] == "ok" and len(r["data"]) == 3 and r["quality"]["flags"] == ["sample"]
    assert r["data"][0]["date"] == "2026-06-01" and r["attempts"][0]["provider"] == "sample"
    assert client.get("/api/data/nope", params=Q).status_code == 404
    assert client.get("/api/data/soil.class").status_code == 400
    assert client.get("/api/data/weather.daily", params=Q).status_code == 400  # a series needs dates
    assert client.get("/api/data/soil.class", params={"lat": 59.33, "lon": 18.07}).json()["status"] == "out_of_coverage"


def test_probe_needs_the_app_header():
    assert client.get("/api/data/probe").status_code == 403
    assert client.get("/api/data/probe", headers={"x-app-request": "1"}).json()["results"]


@pytest.fixture
def live_with_failing_fmi():
    previous = datasource.current()
    src = datasource.LiveSource()

    def boom(q):
        raise ProviderError("FMI", "HTTP 503")
    src.hub.register(Capability("fmi", "weather.daily", Tier.NATIONAL, "observed", boom))
    src.hub.register(Capability("syke_gtk_layers", "context.areas", Tier.NATIONAL, "mapped", boom))
    src.hub.register(Capability("syke_gw", "groundwater.level", Tier.NATIONAL, "observed",
                                lambda q: Payload({"wells": []}, [{"source": "Syke", "dataset": "tubes"}])))
    datasource.use(src)
    yield src
    datasource.use(previous)


def test_live_failure_is_explained_and_explorer_uses_live_sections(live_with_failing_fmi):
    r = client.get("/api/data/weather.daily", params={**Q, "start": "2026-06-01", "end": "2026-06-03"}).json()
    assert r["status"] == "unavailable" and r["attempts"][0]["reason"].endswith("HTTP 503")
    assert any(a["provider"] == "sample" and a["outcome"] == "skipped" for a in r["attempts"])
    gw = client.get("/api/explorer/groundwater", params=Q).json()
    assert gw["status"] == "ok" and gw["provenance"][0]["source"] == "Syke" and gw["quality"]["flags"] == []
    ctx = client.get("/api/explorer/context", params=Q).json()  # no live layer yet: sample, labelled
    assert "sample" in ctx["quality"]["areas"]["flags"]
    assert any(w["code"] == "not_connected" for w in ctx["warnings"])
    health = client.get("/api/data/health").json()["providers"]
    assert health["fmi"]["errors"] == 1 and health["fmi"]["lastError"].endswith("HTTP 503")
