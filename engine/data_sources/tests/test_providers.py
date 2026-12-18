"""Adapters against recorded-format fixtures. No network is used."""
import json
from datetime import date
from pathlib import Path

import pytest

from data_sources.fi import fmi, gtk, http, mml, places, region
from data_sources.fi.tm35fin import from_tm35fin, to_tm35fin

FIX = Path(__file__).parents[1] / "fi/fixtures"


def fake_get(responses):
    def get(provider, url, params=None, **kw):
        key = params.get("storedquery_id") or params.get("typeNames") or params.get("text")
        body = responses[key] if key in responses else responses["*"]
        return json.loads(body) if kw.get("as_json") else body
    return get


def test_projection_round_trip():
    e, n = to_tm35fin(60.17, 24.94)
    assert abs(e - 385700) < 5 and abs(n - 6672127) < 5  # Helsinki
    lat, lon = from_tm35fin(e, n)
    assert abs(lat - 60.17) < 1e-6 and abs(lon - 24.94) < 1e-6


@pytest.mark.parametrize("lat,lon,inside", [
    (65.01, 25.47, True), (60.17, 24.94, True), (60.10, 19.94, True), (69.90, 27.00, True), (69.05, 20.80, True),
    (59.33, 18.07, False), (59.44, 24.75, False), (65.58, 22.15, False), (59.94, 30.31, False), (68.97, 33.08, False)])
def test_coverage_polygon(lat, lon, inside):
    assert region.covered(lat, lon) is inside


def test_every_gazetteer_place_is_covered():
    assert all(region.covered(la, lo) for _, _, la, lo in places.PLACES)


def test_fmi_daily_picks_the_nearest_complete_station(monkeypatch):
    monkeypatch.setattr(http, "get", fake_get({"*": (FIX / "fmi_daily_simple.xml").read_text()}))
    obs = fmi.daily_observations(60.80, 23.49, date(2026, 7, 1), date(2026, 7, 3))
    assert obs["station"]["lat"] == 60.81 and len(obs["days"]) == 3
    first, second, third = obs["days"]
    assert first["rain"] == 0.0 and first["snow"] == 0.0  # -1 means none
    assert second["rain"] == 4.2 and third["rain"] is None  # NaN stays missing
    fmi.add_et0(obs["days"], 60.8, 23.49)
    assert all(2 < d["et0"] < 6 for d in obs["days"])


def test_fmi_forecast_becomes_local_days(monkeypatch):
    monkeypatch.setattr(http, "get", fake_get({"*": (FIX / "fmi_forecast_simple.xml").read_text()}))
    rows = fmi.point_forecast(60.81, 23.49)
    assert [r["date"] for r in rows] == [date(2026, 7, 10), date(2026, 7, 11), date(2026, 7, 12)]
    assert rows[1]["rain"] == pytest.approx(2.4) and rows[1]["pop"] > rows[0]["pop"]
    assert rows[0]["u2"] == pytest.approx(3.0)


def test_fmi_service_exception_is_reported(monkeypatch):
    monkeypatch.setattr(http, "get", fake_get({"*": (FIX / "fmi_exception.xml").read_text()}))
    with pytest.raises(http.ProviderError, match="Invalid parameter"):
        fmi.daily_observations(60.8, 23.5, date(2026, 7, 1), date(2026, 7, 3))


def test_mml_parses_both_coordinate_systems(monkeypatch):
    monkeypatch.setattr(http, "get", fake_get({"*": (FIX / "mml_geocode.json").read_text()}))
    hits = mml.search("Seinäjoki", api_key="test")
    assert [round(h["lat"], 2) for h in hits] == [62.79, 62.79] and hits[0]["region"] == "Seinäjoki"
    monkeypatch.delenv("MML_API_KEY", raising=False)
    with pytest.raises(http.ProviderError, match="MML_API_KEY"):
        mml.search("x")


def test_gtk_soil_name_to_class(monkeypatch):
    monkeypatch.setattr(http, "get", fake_get({"*": (FIX / "gtk_soil.xml").read_text()}))
    assert gtk.soil_at(62.79, 22.84) == {"gtkName": "Hiesusavi", "soilClass": "clay_silt", "layer": gtk.LAYERS[0]}
