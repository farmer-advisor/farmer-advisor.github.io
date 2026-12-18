"""European connectors against recorded-format fixtures and a fake transport. No network is used."""
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from data_sources.eu import catalogue
from data_sources.eu._http import HttpClient, ProviderError, Response
from data_sources.eu.cdse import CdseClient, _yydoy_to_date, parse_statistics, to_geometry
from data_sources.eu.clms import ClmsClient
from data_sources.eu.ecmwf import (Era5LandClient, OpenForecastClient, daily_to_engine, forecast_rows_to_daily,
                                   hourly_to_daily, open_data_url, parse_index, parse_timeseries_csv)
from data_sources.eu.eumetsat import EumetsatClient
from data_sources.eu.eurostat import EurostatClient, jsonstat_to_rows, yield_baseline
from data_sources.eu.jrc_mars import Agri4CastGrid
from data_sources.eu.models import BBox, DailyMet, Point, in_finland
from data_sources.eu.soil_eu import LucasTopsoil, SoilGridsClient, parse_soilgrids, profile_to_engine, saxton_rawls
from data_sources.eu.source import EuData, met_to_row, texture_to_soil_class

FIX = Path(__file__).parents[1] / "eu/fixtures"
TURKU = Point(lat=60.45, lon=22.27)


class FakeTransport:
    """Answers by URL substring; records every call so tests can check what was sent."""

    def __init__(self, routes: dict[str, list[Response] | Response]):
        self.routes = {k: (v if isinstance(v, list) else [v]) for k, v in routes.items()}
        self.calls: list[dict] = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        for key, queue in self.routes.items():
            if key in url:
                return queue.pop(0) if len(queue) > 1 else queue[0]
        raise AssertionError(f"unexpected request {method} {url}")


def ok(payload, status=200) -> Response:
    body = payload if isinstance(payload, bytes) else (payload.encode() if isinstance(payload, str)
                                                       else json.dumps(payload).encode())
    return Response(status, body)


def client(source, routes, **kw) -> tuple[HttpClient, FakeTransport]:
    t = FakeTransport(routes)
    return HttpClient(source, transport=t, backoff=0.0, **kw), t


# ---- shared HTTP layer ---------------------------------------------------------------------
def test_http_retries_server_errors_then_succeeds():
    http, t = client("x", {"example": [ok("busy", 503), ok({"a": 1})]})
    assert http.get_json("https://example.org/a") == {"a": 1}
    assert len(t.calls) == 2


def test_http_does_not_retry_client_errors_and_hints_on_auth():
    http, t = client("x", {"example": ok("nope", 401)})
    with pytest.raises(ProviderError) as e:
        http.get_json("https://example.org/a")
    assert len(t.calls) == 1 and "credentials" in str(e.value) and e.value.status == 401


def test_eu_error_is_also_the_shared_finnish_error():
    from data_sources.fi.http import ProviderError as Shared
    assert isinstance(ProviderError("cdse", "boom"), Shared)
    assert str(ProviderError("cdse", "cdse: boom")) == "cdse: boom"


def test_catalogue_lists_every_module_and_licence():
    assert {"cdse", "clms", "era5land", "ecmwf_open", "jrc_mars", "lucas_soil", "soilgrids", "eumetsat",
            "eurostat"} <= set(catalogue.SOURCES)
    assert all(s.licence and s.attribution for s in catalogue.SOURCES.values())
    assert "Eurostat" in catalogue.as_table()


def test_models_check_finland_and_boxes():
    assert in_finland(60.45, 22.27) and in_finland(69.9, 27.0) and not in_finland(52.5, 13.4)
    with pytest.raises(ValueError):
        BBox(west=20, south=61, east=21, north=60)
    assert BBox.around(TURKU).centre.lat == pytest.approx(60.45)


# ---- CDSE ----------------------------------------------------------------------------------
def test_cdse_statistics_parse_masks_nan_and_errors():
    raw = json.loads((FIX / "cdse_statistics_s2.json").read_text())
    obs = parse_statistics(raw, ["ndvi", "ndmi"])
    assert len(obs) == 4  # two good outputs + two all-cloud outputs; the error interval is skipped
    first = [o for o in obs if o.index == "NDVI"][0]
    assert first.mean == pytest.approx(0.712) and first.valid_pixels == 380 and first.valid_fraction == 0.95
    assert [o for o in obs if o.index == "NDVI"][1].mean is None


def test_cdse_ndvi_series_keeps_clear_days_and_sends_bearer_token():
    stats = (FIX / "cdse_statistics_s2.json").read_text()
    http, t = client("cdse", {"openid-connect/token": ok({"access_token": "T", "expires_in": 600}),
                              "statistics": ok(stats)})
    res = CdseClient("id", "secret", http=http).vegetation_index_series(TURKU, date(2026, 6, 10), date(2026, 6, 16))
    assert res.ok and [d["index"] for d in res.data] == ["NDVI", "NDMI"]
    stat_call = [c for c in t.calls if "statistics" in c["url"]][0]
    assert stat_call["headers"]["Authorization"] == "Bearer T"
    body = json.loads(stat_call["body"])
    assert body["aggregation"]["aggregationInterval"] == {"of": "P1D"}
    assert body["input"]["data"][0]["type"] == "sentinel-2-l2a"
    assert body["aggregation"]["resx"] > body["aggregation"]["resy"]  # degrees widen with latitude
    assert "Copernicus Sentinel" in res.provenance[0].attribution


def test_cdse_without_credentials_reports_how_to_fix():
    res = CdseClient(client_id="", client_secret="").vegetation_index_series(TURKU, date(2026, 6, 1), date(2026, 6, 2))
    assert not res.ok and "CDSE_CLIENT_ID" in res.error["message"]


def test_cdse_stac_search_filters_clouds_and_sorts():
    http, t = client("cdse", {"stac": ok((FIX / "stac_search.json").read_text())})
    res = CdseClient(http=http).search_scenes(BBox.around(TURKU, 0.01), date(2026, 6, 1), date(2026, 6, 30),
                                              max_cloud_pct=50)
    assert res.ok and [s["cloudCoverPct"] for s in res.data] == [3.0, 12.5]
    assert json.loads(t.calls[0]["body"])["filter"]["args"][1] == 50


def test_cdse_geometry_and_phenology_dates():
    g = to_geometry(TURKU)
    assert g["type"] == "Polygon" and len(g["coordinates"][0]) == 5
    assert _yydoy_to_date(26145) == "2026-05-25"
    assert _yydoy_to_date(0) is None
    with pytest.raises(ProviderError):
        to_geometry("not a field")


# ---- ECMWF ---------------------------------------------------------------------------------
def _era5_csv(days: int = 3, accumulated: bool = True) -> str:
    """Synthetic hourly ERA5-Land CSV in the CDS point-series layout, rain 0.1 mm per hour."""
    lines = ["valid_time,latitude,longitude,t2m,d2m,tp,ssrd,u10,v10"]
    t0 = datetime(2026, 6, 1, 0, tzinfo=timezone.utc)
    for h in range(days * 24 + 1):
        t = t0 + timedelta(hours=h)
        hour_of_acc = t.hour if t.hour != 0 else 24  # accumulation since 00 UTC, closed at 00 next day
        tp = 0.0001 * hour_of_acc if accumulated else 0.0001
        ssrd = 1e6 * hour_of_acc if accumulated else 1e6
        temp = 273.15 + 12 + 6 * math.sin((t.hour - 9) / 24 * 2 * math.pi)
        lines.append(f"{t:%Y-%m-%d %H:%M:%S},60.4,22.3,{temp:.2f},{273.15 + 7:.2f},{tp:.6f},{ssrd:.1f},2.0,1.0")
    return "\n".join(lines)


@pytest.mark.parametrize("accumulated", [True, False])
def test_era5_hourly_to_daily_handles_both_accumulation_styles(accumulated):
    days = hourly_to_daily(parse_timeseries_csv(_era5_csv(4, accumulated)))
    full = [d for d in days if d.date in (date(2026, 6, 2), date(2026, 6, 3))]
    assert len(full) == 2
    for d in full:
        assert d.rain_mm == pytest.approx(2.4, abs=0.15)      # 24 h x 0.1 mm
        assert d.rs_mj_m2 == pytest.approx(24, abs=1.5)        # 24 h x 1 MJ
        assert 5 < d.tmin_c < d.tmean_c < d.tmax_c < 19
        assert d.wind10_ms == pytest.approx(math.hypot(2, 1), abs=0.01)


def test_era5_csv_errors_are_explicit():
    with pytest.raises(ProviderError, match="no time column"):
        parse_timeseries_csv("a,b\n1,2")
    with pytest.raises(ProviderError, match="empty"):
        parse_timeseries_csv("# only a comment\n")


def test_era5_client_uses_cds_and_returns_daily(tmp_path):
    class FakeCds:
        def __init__(self):
            self.requests = []

        def retrieve(self, name, request, target):
            self.requests.append((name, request))
            Path(target).write_text(_era5_csv(5))

    cds = FakeCds()
    res = Era5LandClient(cds_client=cds).daily(60.45, 22.27, date(2026, 6, 2), date(2026, 6, 4))
    assert res.ok and [d["date"] for d in res.data] == ["2026-06-02", "2026-06-03", "2026-06-04"]
    name, req = cds.requests[0]
    assert name == "reanalysis-era5-land-timeseries" and req["data_format"] == "csv"
    assert req["location"] == {"latitude": 60.45, "longitude": 22.27}
    assert res.provenance[0].license == "CC-BY 4.0"


def test_era5_client_turns_cds_failures_into_errors():
    class Broken:
        def retrieve(self, *a):
            raise Exception("403 Client Error: required licences not accepted")
    res = Era5LandClient(cds_client=Broken()).daily(60.45, 22.27, date(2026, 6, 2), date(2026, 6, 4))
    assert not res.ok and "Accept the licence" in res.error["message"]


def test_daily_to_engine_computes_et0_and_skips_incomplete_days():
    days = [DailyMet(date=date(2026, 6, 1), tmax_c=20, tmin_c=8, rain_mm=0, rs_mj_m2=22, wind10_ms=3,
                     vapour_pressure_kpa=1.1),
            DailyMet(date=date(2026, 6, 2), tmax_c=18, tmin_c=9, rain_mm=4),          # no radiation
            DailyMet(date=date(2026, 6, 3), tmax_c=None, tmin_c=None, rain_mm=1),    # no temperature
            DailyMet(date=date(2026, 6, 4), rain_mm=0, et0_mm=3.1, et0_method="provider")]
    out, notes = daily_to_engine(days, lat=60.45)
    assert [d.date.day for d in out] == [1, 2, 4]
    assert 2.5 < out[0].et0_mm < 5.5 and out[2].et0_mm == 3.1
    assert any("Hargreaves" in n for n in notes) and any("skipped" in n for n in notes)


def test_open_data_index_and_url():
    found = parse_index((FIX / "ecmwf_open.index").read_text(), ["2t", "tp", "ssrd"])
    assert found == {"2t": (0, 600), "tp": (1300, 500)}  # pressure-level 't' and missing ssrd ignored
    url = open_data_url(datetime(2026, 12, 17, 0, tzinfo=timezone.utc), 24)
    assert url.endswith("/20261217/00z/ifs/0p25/oper/20261217000000-24h-oper-fc.grib2")


def test_open_forecast_fetches_byte_ranges_and_aggregates():
    index = (FIX / "ecmwf_open.index").read_text()
    http, t = client("ecmwf_open", {".index": ok(index), ".grib2": ok(b"GRIB", 206)})
    run = datetime(2026, 12, 17, 0, tzinfo=timezone.utc)

    def decoder(blob, lat, lon):  # stands in for eccodes; tp accumulates 1 mm per 6 h
        step = int(t.calls[-1]["url"].split("-")[-3].rstrip("h"))
        return {"2t": 270.15 + (step % 24) / 6, "tp": step / 6 / 1000}

    res = OpenForecastClient(http=http, decoder=decoder).daily(60.45, 22.27, days=2, run=run, params=["2t", "tp"])
    assert res.ok, res.error
    assert any(c["headers"].get("Range") == "bytes=0-599" for c in t.calls)
    full = [d for d in res.data if d["rain_mm"] is not None and d["date"] == "2026-12-17"]
    assert full and full[0]["rain_mm"] == pytest.approx(3.0, abs=1.01)


def test_forecast_rows_deaccumulate_from_run_start():
    t0 = datetime(2026, 6, 1, 0, tzinfo=timezone.utc)
    rows = [{"time": t0 + timedelta(hours=h), "t2m": 285.0, "tp": h / 6 * 0.001} for h in range(0, 49, 6)]
    days = {d.date: d for d in forecast_rows_to_daily(rows, 6)}
    # Helsinki is UTC+3 in June: steps 24-42 UTC fall on 2 June local time, 1 mm each.
    assert days[date(2026, 6, 2)].rain_mm == pytest.approx(4.0)
    assert date(2026, 6, 3) not in days  # one step only: partial day dropped


# ---- JRC MARS ------------------------------------------------------------------------------
def test_agri4cast_parses_units_and_finds_nearest_cell():
    grid = Agri4CastGrid.from_csv(str(FIX / "agri4cast_grid.csv"))
    cell, km = grid.nearest(60.45, 22.27)
    assert cell.grid_no == "128101" and km < 5
    res = grid.daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 3))
    d = res.data
    assert res.ok and len(d) == 3 and d[0]["rs_mj_m2"] == pytest.approx(21.5) and d[0]["vapour_pressure_kpa"] == pytest.approx(1.02)
    assert d[2]["rain_mm"] is None and d[0]["et0_method"] == "provider"
    far = grid.daily(67.0, 26.0, date(2026, 6, 1), date(2026, 6, 1))
    assert any("km away" in w for w in far.warnings)


def test_agri4cast_reports_missing_columns():
    with pytest.raises(ProviderError, match="column for rain"):
        Agri4CastGrid.from_csv("GRID_NO;DAY\n1;20260101", is_text=True)


# ---- Soil ----------------------------------------------------------------------------------
def test_saxton_rawls_matches_published_loam_values():
    fc, wp = saxton_rawls(40, 20, 2.5)  # loam: FC about 26-29 %, WP about 12-14 %
    assert 24 < fc < 31 and 10 < wp < 15 and fc > wp


def test_soilgrids_parse_units_and_engine_profile():
    horizons = parse_soilgrids(json.loads((FIX / "soilgrids_query.json").read_text()))
    assert horizons[0].clay_pct == 32 and horizons[0].field_capacity_pct_vol == 38
    profile, notes = profile_to_engine(horizons, root_depth_cm=40)
    assert profile.root_depth_mm == 400
    assert 0.1 < profile.awc_mm_per_mm < 0.25
    assert any("Saxton-Rawls" in n for n in notes)  # 30-40 cm had no wv values


def test_soilgrids_client_and_paused_service_message():
    http, _ = client("soilgrids", {"soilgrids": ok((FIX / "soilgrids_query.json").read_text())})
    res = SoilGridsClient(http=http).profile(60.45, 22.27)
    assert res.ok and res.data["engine"]["root_depth_mm"] == 400
    http, _ = client("soilgrids", {"soilgrids": ok("down", 503)}, retries=0)
    res = SoilGridsClient(http=http).profile(60.45, 22.27)
    assert not res.ok and "paused" in res.error["message"]


def test_texture_to_finnish_soil_class():
    assert texture_to_soil_class(25, 35) == "clay_silt"
    assert texture_to_soil_class(10, 55) == "clay"
    assert texture_to_soil_class(90, 3) == "sand"
    assert texture_to_soil_class(60, 8) == "fine_fine_sand"
    assert texture_to_soil_class(30, 20, organic_carbon_g_kg=250) == "peat"
    assert texture_to_soil_class(None, None) is None


def test_lucas_joins_points_and_handles_detection_limits():
    topsoil = "POINT_ID,pH_H2O,OC,P,K\n1001,6.1,25.3,< LOD,180\n1002,5.4,60.0,12,90\n"
    points = "POINT_ID;TH_LAT;TH_LONG\n1001;60.46;22.30\n1002;64.0;25.0\n"
    lucas = LucasTopsoil.from_csv(topsoil, points)
    res = lucas.nearest(60.45, 22.27, k=2, max_km=20)
    assert [r["point_id"] for r in res.data] == ["1001"] and res.data[0]["p_mg_kg"] is None
    assert "ESDAC" in res.provenance[0].license


# ---- EUMETSAT, CLMS, Eurostat ---------------------------------------------------------------
def test_eumetsat_search_and_token():
    fc = {"totalResults": 1, "features": [{"id": "ASCAT_SOMO12_X", "properties": {
        "date": "2026-06-01T09:00:00Z/2026-06-01T09:03:00Z", "title": "ASCAT", "extraInformation": {"size": 900}}}]}
    http, t = client("eumetsat", {"search-products": ok(fc), "/token": ok({"access_token": "E", "expires_in": 3600})})
    c = EumetsatClient("k", "s", http=http)
    res = c.search("ascat_soil_moisture_12km", BBox.around(TURKU, 0.5), date(2026, 6, 1), date(2026, 6, 2))
    assert res.ok and res.data["collection"] == "EO:EUM:DAT:METOP:SOMO12"
    assert "EO%3AEUM%3ADAT%3AMETOP%3ASOMO12" in res.data["products"][0]["download"]
    assert c.token() == "E" and t.calls[-1]["headers"]["Authorization"].startswith("Basic ")


def test_eumetsat_without_keys_explains():
    c = EumetsatClient(key="", secret="")
    with pytest.raises(ProviderError, match="EUMETSAT_CONSUMER_KEY"):
        c.token()


def test_clms_search_and_request_body():
    res_json = {"items": [{"UID": "u1", "title": "HR-VPP", "@id": "https://land.copernicus.eu/x",
                           "dataset_download_information": {"items": [{"@id": "d1", "name": "raster", "full_format": "GTiff"}]}}]}
    http, _ = client("clms", {"@search": ok(res_json)})
    res = ClmsClient(http=http).search("phenology")
    assert res.ok and res.data[0]["downloadOptions"][0]["id"] == "d1"
    body = ClmsClient.request_body("u1", "d1", BBox(west=22, south=60, east=23, north=61),
                                   date(2026, 1, 1), date(2026, 1, 2))
    item = body["Datasets"][0]
    assert item["BoundingBox"] == [61, 23, 60, 22]  # N, E, S, W
    assert item["TemporalFilter"]["EndDate"] - item["TemporalFilter"]["StartDate"] == 86_400_000


def test_clms_without_key_explains(monkeypatch):
    monkeypatch.delenv("CLMS_SERVICE_KEY_FILE", raising=False)
    with pytest.raises(ProviderError, match="CLMS_SERVICE_KEY_FILE"):
        ClmsClient().service_key()


def test_jsonstat_unfolds_in_row_major_order():
    rows = jsonstat_to_rows(json.loads((FIX / "eurostat_apro_cpnh1.json").read_text()))
    cell = [r for r in rows if r.dims["strucpro"] == "YI_HU_EU" and r.dims["geo"] == "FI1C" and r.dims["time"] == "2022"]
    assert cell[0].value == 4.1 and cell[0].labels["geo"] == "Etelä-Suomi"
    missing = [r for r in rows if r.status == ":"]
    assert missing and missing[0].value is None and missing[0].dims["time"] == "2023"


def test_eurostat_client_builds_query_and_baseline():
    http, t = client("eurostat", {"apro_cpnh1": ok((FIX / "eurostat_apro_cpnh1.json").read_text())})
    res = EurostatClient(http=http).regional_crops(crops=["C1300"], regions=["FI19", "FI1C"], last_years=2)
    assert res.ok
    url = t.calls[0]["url"]
    assert "geo=FI19" in url and "geo=FI1C" in url and "lastTimePeriod=2" in url
    base = yield_baseline(res.data, "C1300", "FI19")
    assert base["meanTHa"] == pytest.approx(3.65) and base["n"] == 2


def test_eurostat_error_payload():
    with pytest.raises(ProviderError, match="400"):
        jsonstat_to_rows({"error": {"status": "400", "label": "bad dimension"}})


# ---- the app socket ------------------------------------------------------------------------
class StubEra5:
    def __init__(self):
        self.calls = 0

    def daily(self, lat, lon, start, end):
        from data_sources.eu.models import SourceResult, Provenance
        self.calls += 1
        days = [DailyMet(date=start + timedelta(days=i), tmax_c=15, tmin_c=5, rain_mm=1.0, rs_mj_m2=15,
                         wind10_ms=3, vapour_pressure_kpa=0.9) for i in range((end - start).days + 1)]
        return SourceResult(data=[d.model_dump(mode="json") for d in days],
                            provenance=[Provenance(source="era5land", dataset="stub", url="x", license="CC-BY 4.0",
                                                   attribution="stub")])


def test_eu_data_rows_match_app_shape_and_cache():
    era5 = StubEra5()
    eu = EuData(era5=era5)
    a = eu.daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 10))
    b = eu.daily(60.45, 22.27, date(2026, 6, 3), date(2026, 6, 5))
    assert era5.calls == 1 and len(a["days"]) == 10 and len(b["days"]) == 3
    row = a["days"][0]
    assert {"date", "tmax", "tmin", "tmean", "rain", "snow", "et0", "pop"} <= set(row)
    assert isinstance(row["date"], date) and row["et0"] > 0


def _fmi(fetch):
    """Replace the FMI weather capability of a hub with a stand-in (the hub keeps its rank and coverage)."""
    from data_sources.hub import Capability, Tier
    return Capability("fmi", "weather.daily", Tier.NATIONAL, "observed", fetch, quality=0.95)


def test_live_eu_source_falls_back_when_national_fails():
    import datasource
    from data_sources.fi.http import ProviderError as FiError

    def boom(q):
        raise FiError("fmi", "HTTP 503")
    src = datasource.LiveEuSource(eu_data=EuData(era5=StubEra5()))
    src.hub.register(_fmi(boom))
    out = src.daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 3))
    assert len(out["days"]) == 3 and out["station"]["network"] == "ERA5-Land"
    assert any(w["code"] == "fallback" for w in out["warnings"])
    assert out["quality"]["provider"] == "era5land" and "fallback" in out["quality"]["flags"]


def test_live_eu_source_fills_station_gaps():
    import datasource
    from data_sources.hub import Payload

    def station(q):
        days = [{"date": q.start + timedelta(days=i), "tmax": 14.0, "tmin": 4.0, "tmean": 9.0, "rain": 0.0, "et0": 2.0}
                for i in range((q.end - q.start).days + 1)]
        days[1]["rain"] = None
        return Payload(days, [{"source": "FMI", "dataset": "stub"}], [], {"station": {"id": "1"}})
    src = datasource.LiveEuSource(eu_data=EuData(era5=StubEra5()))
    src.hub.register(_fmi(station))
    out = src.daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 3))
    assert out["days"][1]["rain"] == 1.0 and out["days"][0]["rain"] == 0.0
    assert out["days"][1]["filled"] == {"rain": "era5land"} and out["days"][0]["src"] == "fmi"
    assert any(w["code"] == "gap_fill" for w in out["warnings"])


def test_met_to_row_keeps_missing_values_missing():
    row = met_to_row(DailyMet(date=date(2026, 6, 1), tmax_c=None, tmin_c=None, rain_mm=None), 60.45)
    assert row["rain"] is None and row["et0"] is None and row["tmean"] is None


# ==== round 2: Open-Meteo, EDO, EEA, CAMS, C3S seasonal, GloFAS, more CDSE, Eurostat presets ====
from data_sources.eu.cds_family import (CamsRadiation, GlofasDischarge, SeasonalOutlook, StoreClient,
                                        parse_cams_radiation_csv)
from data_sources.eu.edo import EdoClient, anomaly_level, feature_info_params, parse_feature_info
from data_sources.eu.eea import EeaClient
from data_sources.eu.eurostat import PRESETS, preset
from data_sources.eu.openmeteo import OpenMeteoClient, parse_daily

OM_DAILY = {"latitude": 60.45, "longitude": 22.27, "elevation": 12.0, "timezone": "Europe/Helsinki",
            "daily_units": {"time": "iso8601", "temperature_2m_max": "°C", "precipitation_sum": "mm",
                            "shortwave_radiation_sum": "MJ/m²", "wind_speed_10m_mean": "m/s",
                            "et0_fao_evapotranspiration": "mm", "precipitation_probability_max": "%"},
            "daily": {"time": ["2026-06-01", "2026-06-02"], "temperature_2m_max": [19.2, 16.0],
                      "temperature_2m_min": [7.1, 9.4], "temperature_2m_mean": [13.0, 12.5],
                      "precipitation_sum": [0.0, 5.3], "shortwave_radiation_sum": [24.1, 12.0],
                      "wind_speed_10m_mean": [3.2, 4.5], "et0_fao_evapotranspiration": [3.9, 2.1],
                      "precipitation_probability_max": [5, 80]}}


def test_openmeteo_parse_checks_units_and_reads_pop():
    days, pop = parse_daily(OM_DAILY)
    assert days[1].rain_mm == 5.3 and days[0].et0_mm == 3.9 and pop[date(2026, 6, 2)] == 80
    bad = json.loads(json.dumps(OM_DAILY))
    bad["daily_units"]["wind_speed_10m_mean"] = "km/h"
    with pytest.raises(ProviderError, match="km/h"):
        parse_daily(bad)
    with pytest.raises(ProviderError, match="no daily"):
        parse_daily({"latitude": 1})


def test_openmeteo_forecast_history_and_elevation_requests():
    http, t = client("openmeteo", {"api.open-meteo.com/v1/forecast": ok(OM_DAILY),
                                   "archive-api": ok(OM_DAILY), "elevation": ok({"elevation": [37.0]})})
    om = OpenMeteoClient(http=http, api_key="")
    f = om.forecast(60.45, 22.27, days=2)
    assert f.ok and f.data[1]["pop_pct"] == 80 and "models=ecmwf_ifs025" in t.calls[0]["url"]
    assert "wind_speed_unit=ms" in t.calls[0]["url"] and "Open-Meteo" in f.provenance[0].attribution
    h = om.history(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 2))
    assert h.ok and "models=era5_land" in t.calls[1]["url"]
    assert om.elevation(60.45, 22.27).data == {"elevationM": 37.0}


def test_openmeteo_api_key_switches_to_customer_host():
    http, t = client("openmeteo", {"customer-api.open-meteo.com": ok(OM_DAILY)})
    OpenMeteoClient(http=http, api_key="K").forecast(60.45, 22.27)
    assert t.calls[0]["url"].startswith("https://customer-api.open-meteo.com") and "apikey=K" in t.calls[0]["url"]


def test_edo_feature_info_params_and_parsing():
    p = feature_info_params("smian", 60.45, 22.27, date(2026, 7, 11))
    assert p["QUERY_LAYERS"] == "smian" and p["TIME"] == "2026-07-11" and p["X"] == "1"
    assert parse_feature_info('{"type":"FeatureCollection","features":[{"properties":{"value":"-1.7"}}]}') == -1.7
    assert parse_feature_info("<html><body>Layer smian<br/>value = -0.42</body></html>") == -0.42
    assert parse_feature_info("no data") is None and parse_feature_info("") is None
    assert anomaly_level(-2.3) == "extreme" and anomaly_level(-1.2) == "watch" and anomaly_level(0.4) == "normal"


def test_edo_drought_reads_both_layers_and_survives_cdi_failure():
    sma = ok('{"features":[{"properties":{"value":-1.6}}]}')
    http, t = client("edo", {"LAYERS=smian": sma, "LAYERS=cdiad": ok("err", 500)}, retries=0)
    res = EdoClient(http=http).drought(60.45, 22.27, date(2026, 7, 11))
    assert res.ok and res.data["soilMoistureAnomaly"] == -1.6 and res.data["level"] == "severe"
    assert res.data["cdi"] is None and any("CDI unavailable" in w for w in res.warnings)


def test_edo_falls_back_to_text_format_after_service_exception():
    http, t = client("edo", {"INFO_FORMAT=application%2Fjson": ok("<ServiceException>bad format</ServiceException>"),
                             "INFO_FORMAT=text%2Fplain": ok("value = 2")})
    assert EdoClient(http=http).value("combined_drought_indicator", 60.45, 22.27) == 2.0


def test_eea_natura_inside_and_errors():
    payload = {"features": [{"attributes": {"SITECODE": "FI0200090", "SITENAME": "Saaristomeri", "SITETYPE": "C",
                                            "MS": "FI"}}]}
    http, t = client("eea", {"MapServer/2/query": ok(payload)})
    res = EeaClient(http=http).natura2000(60.2, 21.9)
    assert res.ok and res.data["inside"] and res.data["sites"][0]["typeLabel"] == "Both directives"
    assert "geometry=21.9%2C60.2" in t.calls[0]["url"]
    near = EeaClient(http=http).natura2000(60.2, 21.9, buffer_m=500)
    assert near.data["nearby"] and "distance=500" in t.calls[1]["url"]
    http, _ = client("eea", {"query": ok({"error": {"code": 400, "message": "Invalid query"}})})
    assert not EeaClient(http=http).natura2000(60.2, 21.9).ok


CAMS_CSV = """# Coding: utf-8
# Title: CAMS Radiation Service v4.6 all-sky irradiation
# Latitude (positive North, ISO 19115): 60.4500
# Observation period;TOA;Clear sky GHI;Clear sky BHI;Clear sky DHI;Clear sky BNI;GHI;BHI;DHI;BNI;Reliability
2026-06-01T00:00:00.0/2026-06-02T00:00:00.0;11800.1;8200.5;6000.0;2200.5;9000.0;6650.0;4000.0;2650.0;6100.0;1.0000
2026-06-02T00:00:00.0/2026-06-03T00:00:00.0;11810.0;8210.0;6010.0;2200.0;9010.0;3300.0;900.0;2400.0;1300.0;0.9583
"""


class FakeStore:
    def __init__(self, blob: bytes, url="https://example/api"):
        self.blob, self.url, self.calls = blob, url, []

    def retrieve(self, dataset, request, suffix):
        self.calls.append((dataset, request, suffix))
        return self.blob


def test_cams_radiation_csv_and_coverage():
    rows = parse_cams_radiation_csv(CAMS_CSV)
    assert rows[0]["ghi_mj_m2"] == pytest.approx(23.94) and rows[1]["reliability"] == pytest.approx(0.9583)
    store = FakeStore(CAMS_CSV.encode())
    res = CamsRadiation(store=store).daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 2))
    assert res.ok and store.calls[0][1]["time_step"] == "1day" and store.calls[0][1]["format"] == "csv"
    north = CamsRadiation(store=store).daily(68.0, 25.0, date(2026, 6, 1), date(2026, 6, 2))
    assert not north.ok and "coverage" in north.error["message"]
    with pytest.raises(ProviderError, match="header"):
        parse_cams_radiation_csv("2026-06-01;1;2")


def test_seasonal_outlook_converts_rate_to_monthly_mm():
    store = FakeStore(b"nc")
    reader = lambda blob, lat, lon: {"t2a": [0.8, 1.2, None, 0, 0, 0], "tpara": [1e-8] * 6}
    res = SeasonalOutlook(store=store, reader=reader).outlook(60.45, 22.27, date(2026, 11, 1))
    m = res.data["months"]
    assert res.ok and (m[0]["year"], m[0]["month"]) == (2026, 11) and (m[2]["year"], m[2]["month"]) == (2027, 1)
    assert m[0]["precipAnomalyMm"] == pytest.approx(1e-8 * 30 * 86400 * 1000, abs=0.1) and m[2]["tempAnomalyC"] is None
    req = store.calls[0][1]
    assert req["product_type"] == ["ensemble_mean"] and req["leadtime_month"][-1] == "6"


def test_glofas_request_and_values():
    store = FakeStore(b"nc")
    res = GlofasDischarge(store=store, reader=lambda b, la, lo: [12.0, 14.55]).forecast(61.5, 23.8, date(2026, 5, 1), 2)
    assert res.ok and res.data["dischargeM3s"] == [12.0, 14.55]
    assert store.calls[0][1]["leadtime_hour"] == ["24", "48"]


def test_store_client_without_key_explains(monkeypatch):
    monkeypatch.delenv("ADSAPI_KEY", raising=False)
    res = CamsRadiation(store=StoreClient("ads")).daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 2))
    assert not res.ok and "ADSAPI_KEY" in res.error["message"]


def _stats(outputs: dict[str, float], start="2026-04-10"):
    return {"status": "OK", "data": [{"interval": {"from": f"{start}T00:00:00Z", "to": f"{start}T23:59:59Z"},
                                      "outputs": {k: {"bands": {"B0": {"stats": {"mean": v, "min": v, "max": v,
                                                  "stDev": 0, "sampleCount": 100, "noDataCount": 10}}}}
                                                  for k, v in outputs.items()}}]}


def test_cdse_snow_swi_otci_and_dem():
    http, t = client("cdse", {"openid-connect/token": ok({"access_token": "T", "expires_in": 600}),
                              "statistics": [ok(_stats({"snow": 0.75})), ok(_stats({"SWI005": 40, "SWI020": 55.5, "SWI060": 61})),
                                             ok(_stats({"otci": 2.1})), ok(_stats({"dem": 41.27}))]})
    c = CdseClient("id", "s", http=http)
    assert c.snow_fraction(TURKU, date(2026, 4, 1), date(2026, 4, 30)).data[0]["mean"] == 0.75
    swi = c.soil_water_index(TURKU, date(2026, 5, 1), date(2026, 5, 31))
    assert swi.ok and {d["index"] for d in swi.data} == {"SWI005", "SWI020", "SWI060"}
    body = json.loads([x for x in t.calls if "statistics" in x["url"]][1]["body"])
    assert body["input"]["data"][0]["type"].startswith("byoc-d0413fe0") and body["aggregation"]["aggregationInterval"]["of"] == "P10D"
    ring = body["input"]["bounds"]["geometry"]["coordinates"][0]
    assert ring[1][0] - ring[0][0] == pytest.approx(0.16)  # widened for 12.5 km pixels
    assert c.olci_chlorophyll(TURKU, date(2026, 6, 1), date(2026, 6, 2)).data[0]["index"] == "OTCI"
    assert c.elevation(TURKU).data == {"elevationM": 41.3}


def test_eurostat_presets():
    assert {"crop_production_regions", "organic_area", "fertiliser_use"} <= set(PRESETS)
    assert not preset("nope").ok
    http, t = client("eurostat", {"org_cropar": ok((FIX / "eurostat_apro_cpnh1.json").read_text())})
    from data_sources.eu.eurostat import EurostatClient as EC
    assert preset("organic_area", EC(http=http)).ok and "geo=FI" in t.calls[0]["url"]


class _Fail:
    def daily(self, *a, **k):
        from data_sources.eu.models import SourceResult
        return SourceResult(error={"source": "x", "message": "down", "status": 503, "retryable": True})


def test_eu_data_falls_back_to_open_meteo_for_history_and_forecast():
    http, _ = client("openmeteo", {"archive-api": ok(OM_DAILY), "v1/forecast": ok(OM_DAILY)})
    eu = EuData(era5=_Fail(), forecast=_Fail(), openmeteo=OpenMeteoClient(http=http, api_key=""))
    h = eu.daily(60.45, 22.27, date(2026, 6, 1), date(2026, 6, 2))
    assert [r["rain"] for r in h["days"]] == [0.0, 5.3] and h["days"][0]["et0"] == 3.9
    assert any("Open-Meteo" in w["message"] for w in h["warnings"])
    f = eu.forecast(60.45, 22.27, date(2026, 6, 1), 2)
    assert [r["pop"] for r in f["days"]] == [5.0, 80.0] and not any(w["code"] == "pop_missing" for w in f["warnings"])


def test_catalogue_has_round_two_sources():
    assert {"openmeteo", "edo", "eea_natura", "cams_radiation", "c3s_seasonal", "glofas", "clms_swi"} <= set(catalogue.SOURCES)


def test_hub_discovers_round_two_capabilities():
    from data_sources.hub.discovery import discover
    caps, problems = discover(("data_sources.eu",))
    assert not [p for p in problems if "cdse" in p["module"] or "eurostat" in p["module"]], problems
    found = {(c.provider, c.variable) for c in caps}
    assert {("cdse_swi", "soil.moisture"), ("cdse_snow", "snow.cover"), ("cdse_olci", "vegetation.chlorophyll"),
            ("cdse_s1", "vegetation.backscatter"), ("cdse_hrvpp", "vegetation.phenology"),
            ("eurostat_organic_area", "stats.organic_area")} <= found


def test_hub_snow_capability_fetches_through_cdse(monkeypatch):
    from data_sources.eu import cdse
    from data_sources.hub import Query
    http, _ = client("cdse", {"openid-connect/token": ok({"access_token": "T", "expires_in": 600}),
                              "statistics": ok(_stats({"snow": 0.2}))})
    monkeypatch.setattr(cdse, "CdseClient", lambda: CdseClient("id", "s", http=http))
    snow = next(c for c in cdse.hub_capabilities() if c.variable == "snow.cover")
    pay = snow.fetch(Query.make("snow.cover", 60.45, 22.27, date(2026, 4, 1), date(2026, 4, 30)))
    assert pay.data[0]["mean"] == 0.2 and pay.provenance[0]["source"] == "cdse"
