"""Second round of Finnish connectors: FMI extras, field context layers, Digitraffic, MML elevation and parcels.
Offline: http.get is replaced by a function that builds answers in the providers' documented shapes."""
from datetime import date, datetime, timedelta, timezone

import pytest

from data_sources.fi import context_fi, digitraffic, fmi_more, gtk, http, mml_more


def simple_xml(rows):
    """rows: (lat, lon, iso_time, name, value) -> FMI 'simple' feature collection."""
    members = "".join(
        f'<wfs:member><BsWfs:BsWfsElement gml:id="x"><BsWfs:Location><gml:Point gml:id="p"><gml:pos>{la} {lo}</gml:pos>'
        f'</gml:Point></BsWfs:Location><BsWfs:Time>{t}</BsWfs:Time><BsWfs:ParameterName>{n}</BsWfs:ParameterName>'
        f'<BsWfs:ParameterValue>{v}</BsWfs:ParameterValue></BsWfs:BsWfsElement></wfs:member>'
        for la, lo, t, n, v in rows)
    return ('<?xml version="1.0" encoding="UTF-8"?><wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" '
            'xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:BsWfs="http://xml.fmi.fi/schema/wfs/2.0">'
            f'{members}</wfs:FeatureCollection>')


def router(table):
    """Fake http.get: the first key found in the URL or the stored query id picks the answer."""
    calls = []

    def get(provider, url, params=None, **kw):
        calls.append((provider, url, params))
        p = dict(params) if params else {}
        probe = f"{url} {p.get('storedquery_id', '')} {p.get('typeNames', '')} {p.get('request', '')}"
        for key, answer in table.items():
            if key in probe:
                return answer(p) if callable(answer) else answer
        raise http.ProviderError(provider, f"no fake answer for {probe}", url)
    get.calls = calls
    return get


# ------------------------------------------------------------------------------------------------ FMI
def test_soil_observations_pick_nearest_station_and_pivot(monkeypatch):
    t = "2026-06-01T12:00:00Z"
    xml = simple_xml([(60.81, 23.50, t, "TSA", 11.2), (60.81, 23.50, t, "WSOIL", 0.31),
                      (61.50, 24.00, t, "TSA", 12.0), (60.82, 23.51, t, "TSA", "NaN")])
    monkeypatch.setattr(http, "get", router({"soil::hourly": xml}))
    out = fmi_more.soil_observations(60.81, 23.49)
    assert out["station"]["lat"] == 60.81 and out["hours"][0]["TSA"] == 11.2 and out["hours"][0]["WSOIL"] == 0.31
    assert out["provenance"][0]["license"] == "CC BY 4.0"


def test_radiation_daily_integral(monkeypatch):
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    rows = [(60.81, 23.5, (start + timedelta(minutes=m)).isoformat().replace("+00:00", "Z"), "GLOB_1MIN", 250.0)
            for m in range(1440)]
    monkeypatch.setattr(http, "get", router({"radiation": simple_xml(rows)}))
    out = fmi_more.radiation(60.81, 23.49, date(2026, 6, 1), date(2026, 6, 1))
    assert out["days"][0]["rsMJm2"] == pytest.approx(21.6)  # 250 W/m2 all day


def test_radiation_refuses_long_ranges():
    with pytest.raises(http.ProviderError):
        fmi_more.radiation(60.8, 23.5, date(2026, 6, 1), date(2026, 6, 20))


def test_lightning_counts_only_strikes_in_radius(monkeypatch):
    t = "2026-07-01T15:00:00Z"
    xml = simple_xml([(60.82, 23.50, t, "peak_current", -12.0), (60.82, 23.50, t, "multiplicity", 1),
                      (61.20, 23.50, t, "peak_current", 5.0)])
    monkeypatch.setattr(http, "get", router({"lightning": xml}))
    out = fmi_more.lightning(60.81, 23.49, radius_km=10)
    assert out["count"] == 1 and out["nearestKm"] < 2 and out["strikes"][0]["peak_current"] == -12.0


def test_monthly_normals(monkeypatch):
    xml = simple_xml([(60.81, 23.5, f"1991-{m:02d}-01T00:00:00Z", "TAP1M", m * 1.0) for m in range(1, 13)])
    monkeypatch.setattr(http, "get", router({"30year": xml}))
    out = fmi_more.monthly_normals(60.81, 23.49)
    assert len(out["months"]) == 12 and out["months"][6]["TAP1M"] == 7.0


# ------------------------------------------------------------------------------------------------ context
GW = {"features": [{"attributes": {"PvAlueNimi": "Kankaanpää", "PvAlueTunn": "0921401", "PvAlueLuok": "1",
                                   "KuntaNimi": "Liminka", "TilaMaara": "Hyvä", "TilaKemia": "Hyvä",
                                   "RiskiArvio": "Ei riskiä", "URL_PovetL": "https://example.invalid/pv"}}]}
ACID = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {
    "GmlID": "a.1", "ESIINTYMISTODENNAKOISYYS": "Suuri", "SHAPE.AREA": 1.0}}]}


def test_field_context_combines_layers_and_survives_one_failure(monkeypatch):
    monkeypatch.setattr(http, "get", router({
        "Pohjavesialueet": GW, "TUKES_UUSI": {"features": []},
        "happamat_sulfaattimaat": ACID,
        "tutkitut_turvealueet": {"error": "not used"}}))  # wrong shape for WFS -> warning, not crash
    out = context_fi.field_context(64.81, 25.41)
    gw = out["data"]["groundwaterArea"]
    assert gw["inside"] and gw["class"] == "1" and "Important" in gw["classText"]
    assert out["data"]["natura2000"] == {"inside": False, "name": None}
    assert out["data"]["acidSulfateSoil"]["probability"] == "Suuri"
    assert out["data"]["peatArea"] is None and out["warnings"][0]["code"] == "peatArea_unavailable"
    assert len(out["provenance"]) == 3


def test_arcgis_error_body_is_reported(monkeypatch):
    monkeypatch.setattr(http, "get", router({"query": {"error": {"code": 400, "message": "Invalid", "details": ["x"]}}}))
    with pytest.raises(http.ProviderError, match="ArcGIS error 400"):
        context_fi.arcgis_point_query(context_fi.NATURA_LAYER, 64.8, 25.4)


# ------------------------------------------------------------------------------------------------ GTK layers
def test_gtk_falls_back_from_unmapped_20k_to_coarser_map(monkeypatch):
    unmapped = ('<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0"><wfs:member><a><PINTAMAALAJI>'
                'Kartoittamaton (0)</PINTAMAALAJI></a></wfs:member></wfs:FeatureCollection>')
    savi = unmapped.replace("Kartoittamaton (0)", "Savi")
    monkeypatch.setattr(http, "get", router({"maapera_20k": unmapped, "maapera_50k": unmapped, "maapera_200k": savi}))
    hit = gtk.soil_at(64.8, 25.4)
    assert hit["gtkName"] == "Savi" and hit["layer"].endswith("maapera_200k_maalajit")


# ------------------------------------------------------------------------------------------------ Digitraffic
STATIONS = {"type": "FeatureCollection", "features": [
    {"id": 1001, "geometry": {"type": "Point", "coordinates": [24.5964, 60.2282, 0]},
     "properties": {"id": 1001, "name": "vt1_Espoo_Nupuri", "collectionStatus": "GATHERING"}},
    {"id": 1700, "geometry": {"type": "Point", "coordinates": [25.40, 64.80, 0]},
     "properties": {"id": 1700, "name": "vt8_Liminka", "collectionStatus": "GATHERING"}},
    {"id": 1701, "geometry": {"type": "Point", "coordinates": [25.41, 64.81, 0]},
     "properties": {"id": 1701, "name": "removed", "collectionStatus": "REMOVED_PERMANENTLY"}}]}
DATA = {"id": 1700, "dataUpdatedTime": "2026-12-18T00:04:54Z", "sensorValues": [
    {"id": 1, "stationId": 1700, "name": "ILMA", "shortName": "Ilma", "measuredTime": "2026-12-18T00:04:54Z",
     "unit": "°C", "value": -3.1},
    {"id": 2, "stationId": 1700, "name": "KASTEPISTE", "shortName": "Kaste", "measuredTime": "2026-12-18T00:04:54Z",
     "unit": "°C", "value": -4.0}]}


def test_digitraffic_nearest_working_station(monkeypatch):
    monkeypatch.setattr(http, "get", router({"/stations/1700/data": DATA, "/stations": STATIONS}))
    out = digitraffic.latest_near(64.81, 25.41)
    assert out["station"]["id"] == 1700 and out["values"] == {"airTempC": -3.1, "dewPointC": -4.0}
    assert out["provenance"][0]["attribution"].startswith("Fintraffic")


# ------------------------------------------------------------------------------------------------ MML
GRID = """ncols 5
nrows 5
xllcorner 400000
yllcorner 7190000
cellsize 2
NODATA_value -9999
10 10 10 10 10
11 11 11 11 11
12 12 12 12 12
13 13 13 13 13
14 14 14 14 -9999
"""
CAPS = ('<wcs:Capabilities xmlns:wcs="http://www.opengis.net/wcs/2.0"><wcs:Contents>'
        '<wcs:CoverageSummary><wcs:CoverageId>ortokuva_vari</wcs:CoverageId></wcs:CoverageSummary>'
        '<wcs:CoverageSummary><wcs:CoverageId>korkeusmalli_10m</wcs:CoverageId></wcs:CoverageSummary>'
        '<wcs:CoverageSummary><wcs:CoverageId>korkeusmalli_2m</wcs:CoverageId></wcs:CoverageSummary>'
        '</wcs:Contents></wcs:Capabilities>')


def test_mml_elevation_discovers_dem_and_computes_slope(monkeypatch):
    monkeypatch.setenv("MML_API_KEY", "k")
    monkeypatch.delenv("MML_DEM_COVERAGE", raising=False)
    fake = router({"GetCapabilities": CAPS, "GetCoverage": GRID})
    monkeypatch.setattr(http, "get", fake)
    out = mml_more.elevation(64.81, 25.41)
    assert out["coverage"] == "korkeusmalli_2m" and out["elevationM"] == 12 and out["reliefM"] == 4
    assert out["meanSlopeDeg"] == pytest.approx(26.57, abs=0.01)  # 1 m rise per 2 m cell
    coverage_call = fake.calls[-1][2]
    assert ("coverageId", "korkeusmalli_2m") in coverage_call and ("api-key", "k") in coverage_call


def test_mml_needs_a_key(monkeypatch):
    monkeypatch.delenv("MML_API_KEY", raising=False)
    with pytest.raises(http.ProviderError, match="MML_API_KEY"):
        mml_more.elevation(64.8, 25.4)


def test_mml_property_parcel(monkeypatch):
    monkeypatch.setenv("MML_API_KEY", "k")
    monkeypatch.delenv("MML_PARCEL_COLLECTION", raising=False)
    monkeypatch.setattr(http, "get", router({
        "/items": {"features": [{"properties": {"kiinteistotunnus": "42540100030012", "palstanumero": 1}}]},
        "/collections": {"collections": [{"id": "ProjisoidunPalstanSijaintitiedot"},
                                         {"id": "PalstanSijaintitiedot", "title": "Palstan sijaintitiedot"}]}}))
    out = mml_more.property_at(64.81, 25.41)
    assert out["found"] and out["propertyId"] == "42540100030012"
