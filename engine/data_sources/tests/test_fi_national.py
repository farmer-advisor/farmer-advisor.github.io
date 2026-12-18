"""National Finnish connectors (Luke, Ruokavirasto, Syke, Statistics Finland, Traficom) against recorded-shape
fixtures. No network is used: a FakeTransport replays the JSON a provider would send."""
import json
from datetime import date
from pathlib import Path

import pytest

from data_sources.fi import luke, ruokavirasto, statfi, syke, traficom
from data_sources.fi._shared import ConnectorError, SourceResult, guarded, point_in_polygon, wgs84_to_tm35fin
from data_sources.fi.pxweb import build_query, estimate_cells, parse_metadata

FIX = Path(__file__).parents[1] / "fi/fixtures"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class FakeTransport:
    """Answers by matching a substring of the URL. Records every call for assertions."""

    def __init__(self, get=None, post=None):
        self.get, self.post, self.calls = get or {}, post or {}, []

    def _pick(self, table, url):
        for key, value in table.items():
            if key in url:
                return value(url) if callable(value) else value
        raise ConnectorError("fake", f"no fixture for {url}", url=url)

    def get_json(self, url, params=None):
        self.calls.append(("GET", url, params))
        return self._pick(self.get, url)

    def post_json(self, url, body):
        self.calls.append(("POST", url, body))
        return self._pick(self.post, url)


# ------------------------------------------------------------------------------------------------ shared
def test_guarded_turns_failures_into_error_sections():
    def boom():
        raise ValueError("bad")
    res = guarded("demo", boom)
    assert not res.ok and res.data is None and "unexpected ValueError" in res.error["message"]
    res = guarded("demo", lambda: (_ for _ in ()).throw(ConnectorError("demo", "down", hint="retry")))
    assert res.error["hint"] == "retry"


def test_point_in_polygon_with_hole():
    shell = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    hole = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
    assert point_in_polygon(1, 1, [shell, hole])
    assert not point_in_polygon(5, 5, [shell, hole])
    assert not point_in_polygon(11, 5, [shell])


# ------------------------------------------------------------------------------------------------ pxweb
def test_pxweb_query_body_and_cell_estimate():
    table = parse_metadata("u", load("luke_sattil_meta.json"))
    body = build_query({"A": ["2026"], "MK": "MK17", "LJ": "*"})
    assert body["response"]["format"] == "json"
    assert body["query"][2]["selection"] == {"filter": "all", "values": ["*"]}
    assert estimate_cells(table, {"A": ["2026"], "MK": ["MK17"], "INFO": ["hehtaarisato"], "TUOTT": ["SSS"],
                                  "LJ": "*"}) == 4


# ------------------------------------------------------------------------------------------------ Luke
def luke_conn():
    t = FakeTransport(get={"0200_sattil.px": load("luke_sattil_meta.json")},
                      post={"0200_sattil.px": load("luke_sattil_data.json")})
    return luke.LukeConnector(transport=t), t


def test_luke_regional_yields_pivot_measures_into_one_record():
    conn, t = luke_conn()
    res = conn.crop_yields(region="Pohjois-Pohjanmaa", crops=["barley", "oats"], years=[2026])
    assert res.ok, res.error
    barley = next(r for r in res.data if r.cropCode == "1310")
    assert barley.yieldKgPerHa == 3640 and barley.areaThousandHa == 85.2 and barley.totalMillionKg == 310.2
    assert barley.region == "Pohjois-Pohjanmaa" and barley.year == 2026
    assert res.provenance.license.startswith("CC BY 4.0") and "Luke" in res.provenance.attribution
    body = [c for c in t.calls if c[0] == "POST"][0][2]
    sel = {q["code"]: q["selection"]["values"] for q in body["query"]}
    assert sel["MK"] == ["MK17"] and set(sel["LJ"]) == {"1310", "1400"} and sel["TUOTT"] == ["SSS"]


def test_luke_unknown_crop_is_an_error_with_hint():
    conn, _ = luke_conn()
    res = conn.crop_yields(region="MK17", crops=["quinoa"], years=[2026])
    assert not res.ok and "quinoa" in res.error["message"]


@pytest.mark.parametrize("given,code", [("17", "MK17"), ("mk01", "MK01"), ("lappi", "MK19"), ("SSS", "SSS")])
def test_luke_region_codes(given, code):
    assert luke.region_code(given) == code


# ------------------------------------------------------------------------------------------------ Ruokavirasto
def test_ruokavirasto_parcel_at_point_returns_the_containing_parcel():
    t = FakeTransport(get={"geoserver/wfs": load("ruokavirasto_gsaa.json")})
    res = ruokavirasto.RuokavirastoConnector(transport=t).parcel_at(64.81, 25.41, year=2025)
    assert res.ok, res.error
    p = res.data
    assert p.cropCode == "1310" and p.cropNameFi == "Rehuohra" and p.organic is False
    assert p.areaHa == 2.0 and p.computedAreaHa == pytest.approx(2.0, abs=0.01)
    assert abs(p.centroid[0] - 64.81) < 0.001 and abs(p.centroid[1] - 25.41) < 0.001
    params = t.calls[0][2]
    assert params["typeNames"] == "inspire:LandUse.ExistingLandUse.GSAAAgriculturalParcel.2025"
    assert params["bbox"].endswith("urn:ogc:def:crs:EPSG::3067")
    ring = p.wgs84_polygon()["coordinates"][0]
    assert len(ring) == 5 and 25.40 < ring[0][0] < 25.42  # lon first, like GeoJSON


def test_ruokavirasto_nearest_parcel_when_point_is_outside():
    t = FakeTransport(get={"geoserver/wfs": load("ruokavirasto_gsaa.json")})
    e, n = wgs84_to_tm35fin(64.81, 25.41)
    from data_sources.fi._shared import tm35fin_to_wgs84
    lat, lon = tm35fin_to_wgs84(e + 110, n)  # in the 20 m gap between the two parcels
    res = ruokavirasto.RuokavirastoConnector(transport=t).parcel_at(lat, lon, year=2025)
    assert res.ok and res.data is not None
    assert any("No parcel contains the point" in note for note in res.provenance.notes)


def test_ruokavirasto_rejects_points_outside_finland_and_old_years():
    conn = ruokavirasto.RuokavirastoConnector(transport=FakeTransport())
    assert "outside Finland" in conn.parcel_at(59.33, 18.07).error["message"]
    assert not conn.parcels_in_bbox((0, 0, 1, 1), year=2015).ok


def test_ruokavirasto_latest_year_follows_publication_lag():
    assert ruokavirasto.RuokavirastoConnector.latest_year(date(2026, 12, 17)) == 2025
    assert ruokavirasto.RuokavirastoConnector.latest_year(date(2026, 3, 1)) == 2024


# ------------------------------------------------------------------------------------------------ Syke
def syke_conn():
    pages = load("syke_paikka.json")
    t = FakeTransport(get={"Paikka?$skip=2": pages["page2"], "odata/Paikka": pages["page1"],
                           "odata/Virtaama": load("syke_virtaama.json")})
    return syke.SykeConnector(transport=t), t


def test_syke_follows_next_links_and_sorts_by_distance():
    conn, t = syke_conn()
    res = conn.nearest_stations(64.81, 25.41, limit=3)
    assert res.ok, res.error
    assert [s.id for s in res.data] == [1001, 1003, 1002]  # station without coordinates is dropped
    assert res.data[0].distanceKm < 3
    assert sum(1 for c in t.calls if "Paikka" in c[1]) == 2


def test_syke_series_keeps_missing_values_as_none():
    conn, t = syke_conn()
    res = conn.series("Virtaama", 1001, date(2026, 5, 1), date(2026, 5, 3))
    assert res.ok, res.error
    assert [v.value for v in res.data] == [42.5, None, 38.0]
    assert "m3/s" in res.provenance.notes[0]
    flt = t.calls[-1][2]["$filter"]
    assert "Paikka_Id eq 1001" in flt and "datetime'2026-05-01T00:00:00'" in flt


def test_syke_series_rejects_reversed_dates():
    conn, _ = syke_conn()
    assert not conn.series("Virtaama", 1001, date(2026, 5, 3), date(2026, 5, 1)).ok


# ------------------------------------------------------------------------------------------------ Statistics Finland
def test_statfi_input_price_index_for_fertilisers():
    t = FakeTransport(get={"statfin_ttohi_pxt_11h6.px": load("statfi_ttohi_meta.json")},
                      post={"statfin_ttohi_pxt_11h6.px": load("statfi_ttohi_data.json")})
    res = statfi.StatFinConnector(transport=t).input_price_index(items=["fertilisers and soil"], last_periods=2)
    assert res.ok, res.error
    index = [p for p in res.data if p.measure.startswith("Index")]
    assert [p.value for p in index] == [231.4, 228.9]
    assert next(p for p in res.data if p.period == "2025Q2" and p.measure.startswith("Quarterly")).value is None
    assert res.provenance.attribution == "Source: Statistics Finland"


# ------------------------------------------------------------------------------------------------ Traficom
def traficom_conn():
    return traficom.TraficomConnector(transport=FakeTransport(get={"uas-reservations": load("traficom_uas_zones.json")}))


def test_traficom_polygon_zone_needs_authorisation():
    res = traficom_conn().check_point(65.0, 25.35, height_m=100)
    assert res.ok, res.error
    assert [z.identifier for z in res.data.zones] == ["EFOUUAS"]  # high-floor zone does not reach 100 m
    assert res.data.maxSeverity == 2 and "authorisation" in res.data.verdict


def test_traficom_circle_zone_in_feet_is_prohibited():
    res = traficom_conn().check_point(64.81, 25.41)
    assert res.data.maxSeverity == 3 and "prohibited" in res.data.verdict
    zone = res.data.zones[0]
    assert zone.volumes[0].upperM == pytest.approx(152.4)


def test_traficom_no_zone():
    res = traficom_conn().check_point(62.0, 28.0)
    assert res.data.zones == [] and res.data.maxSeverity == 0
    assert "not a flight authorisation" in " ".join(res.provenance.notes)


def test_traficom_bad_payload_is_an_error():
    conn = traficom.TraficomConnector(transport=FakeTransport(get={"uas": {"oops": 1}}))
    assert not conn.zones().ok


def test_syke_hub_capabilities_snow(monkeypatch):
    from data_sources.hub import Query
    caps = {c.variable: c for c in syke.hub_capabilities()}
    assert set(caps) == {"hydrology.snow", "hydrology.evaporation"}
    pages = load("syke_paikka.json")
    fake = FakeTransport(get={"Paikka?$skip=2": pages["page2"], "odata/Paikka": pages["page1"],
                              "odata/LumiPiste": load("syke_virtaama.json")})
    monkeypatch.setattr(syke, "default_transport", lambda provider="fi": fake)
    caps = {c.variable: c for c in syke.hub_capabilities()}
    out = caps["hydrology.snow"].fetch(Query.make("hydrology.snow", lat=64.81, lon=25.41,
                                                  start=date(2026, 5, 1), end=date(2026, 5, 3)))
    assert out.data["station"]["id"] == 1001 and out.data["values"][0]["value"] == 42.5
    assert out.provenance[0]["license"].startswith("CC BY 4.0")
