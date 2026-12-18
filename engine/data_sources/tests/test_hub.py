"""Unified data layer: ranking, fallback, fusion, cache, rate limits, circuit breaker, discovery, health.

Every provider here is a stand-in or a fixture-backed connector. No network is used.
"""
import sys
import textwrap
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

from data_sources.fi import http, region
from data_sources.hub import (AnswerCache, Capability, CircuitBreaker, DataHub, Payload, Query, RateLimiter, RateSpec,
                              Tier, default_hub)
from data_sources.hub import adapters_fi, adapters_sample
from data_sources.hub.discovery import discover
from data_sources.hub.fusion import find_gaps, merge_series, value_sources

FIX = Path(__file__).parents[1] / "fi/fixtures"
JOKIOINEN = (60.81, 23.49)
D0, D1 = date(2026, 6, 1), date(2026, 6, 5)


def rows(start, end, **fixed):
    out = []
    for i in range((end - start).days + 1):
        r = {"date": start + timedelta(days=i), "tmax": 15.0, "tmin": 5.0, "tmean": 10.0, "rain": 1.0, "et0": 2.0}
        r.update(fixed)
        out.append(r)
    return out


class Counter:
    """A provider stand-in that counts calls and can be told to fail or return holes."""

    def __init__(self, make=None, fail=False):
        self.calls, self.make, self.fail = 0, make, fail

    def __call__(self, q):
        self.calls += 1
        if self.fail:
            raise http.ProviderError("stub", "HTTP 503")
        return self.make(q) if self.make else Payload(rows(q.start, q.end), [{"source": "stub", "dataset": "x"}])


def cap(provider, fetch, tier=Tier.NATIONAL, kind="observed", variable="weather.daily", **kw):
    return Capability(provider, variable, tier, kind, fetch, quality=kw.pop("quality", 0.9), **kw)


def hub(*caps, mode="live", **kw):
    return DataHub(caps, mode=mode, env=kw.pop("env", {}), cache=kw.pop("cache", AnswerCache(directory="")), **kw)


# ------------------------------------------------------------------------------------------- ranking
def test_national_is_asked_before_european_and_answers():
    national, european = Counter(), Counter()
    h = hub(cap("eu", european, Tier.EUROPEAN, "reanalysis"), cap("fmi", national))
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert ans.status == "ok" and ans.provider == "fmi" and national.calls == 1 and european.calls == 0
    assert ans.flags == [] and ans.confidence == pytest.approx(0.9)
    assert all(r["src"] == "fmi" for r in ans.data)


def test_falls_back_when_national_fails_and_says_why():
    h = hub(cap("fmi", Counter(fail=True)), cap("era5", Counter(), Tier.EUROPEAN, "reanalysis", quality=0.8))
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert ans.provider == "era5" and "fallback" in ans.flags
    assert [(a.provider, a.outcome) for a in ans.attempts] == [("fmi", "error"), ("era5", "ok")]
    assert "HTTP 503" in ans.attempts[0].reason and ans.attempts[1].role == "fallback"
    assert ans.confidence == pytest.approx(0.6)  # 0.8 quality x 0.75 for reanalysis


def test_missing_credentials_and_coverage_are_skipped_not_called():
    locked, abroad, open_ = Counter(), Counter(), Counter()
    h = hub(cap("cdse", locked, credentials=("CDSE_CLIENT_ID",)),
            cap("abroad", abroad, coverage=lambda la, lo: False), cap("open", open_, Tier.EUROPEAN))
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert locked.calls == abroad.calls == 0 and ans.provider == "open"
    reasons = {a.provider: a.reason for a in ans.attempts}
    assert reasons["cdse"] == "missing credentials: CDSE_CLIENT_ID" and reasons["abroad"] == "outside coverage"


def test_european_tier_can_be_switched_off():
    eu = Counter()
    h = hub(cap("fmi", Counter(fail=True)), cap("era5", eu, Tier.EUROPEAN), european=False)
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert ans.status == "unavailable" and eu.calls == 0
    assert ans.errors() == [{"provider": "fmi", "message": "ProviderError: stub: HTTP 503"}]


# --------------------------------------------------------------------------------------------- fusion
def test_lower_ranked_source_fills_gaps_and_every_value_keeps_its_source():
    def holey(q):
        r = rows(q.start, q.end)
        r[1]["rain"] = None
        return Payload([x for x in r if x["date"] != D1], [{"source": "FMI", "dataset": "obs"}])
    filler = Counter(lambda q: Payload(rows(q.start, q.end, rain=7.0, tmax=99.0), [{"source": "era5", "dataset": "re"}]))
    h = hub(cap("fmi", Counter(holey), quality=1.0), cap("era5", filler, Tier.EUROPEAN, "reanalysis", quality=0.8))
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert ans.status == "ok" and ans.contributors == ["fmi", "era5"] and "gap_filled" in ans.flags
    by_day = {r["date"]: r for r in ans.data}
    assert by_day[D0 + timedelta(days=1)]["rain"] == 7.0 and by_day[D0 + timedelta(days=1)]["tmax"] == 15.0
    assert by_day[D0 + timedelta(days=1)]["filled"] == {"rain": "era5"}
    assert by_day[D1]["src"] == "era5" and by_day[D1]["tmax"] == 99.0  # a missing day comes whole
    assert value_sources(by_day[D0 + timedelta(days=1)], ["tmax", "rain"]) == {"tmax": "fmi", "rain": "era5"}
    assert filler.calls == 1 and ans.query.start == D0  # one fill request for the gap span only
    assert 0.6 < ans.confidence < 1.0 and {p["source"] for p in ans.provenance} == {"FMI", "era5"}


def test_sample_never_fills_real_data_and_slow_sources_wait_for_permission():
    def holey(q):
        r = rows(q.start, q.end)
        r[0]["rain"] = None
        return Payload(r)
    sample, slow = Counter(), Counter()
    h = hub(cap("fmi", Counter(holey)), cap("cds", slow, Tier.EUROPEAN, slow=True),
            cap("sample", sample, Tier.SAMPLE, "sample"))
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert sample.calls == slow.calls == 0 and ans.status == "partial" and "incomplete" in ans.flags
    assert any(a.provider == "cds" and "FIELD_FUSE_SLOW" in a.reason for a in ans.attempts)


def test_merge_series_never_overwrites():
    base = rows(D0, D0 + timedelta(days=1))
    out, filled, added = merge_series(base, rows(D0, D0 + timedelta(days=2), rain=9.0), "x", ("rain",))
    assert filled == 0 and added == 1 and out[0]["rain"] == 1.0 and out[2]["src"] == "x"
    assert find_gaps(out, ("tmax", "rain"), D0, D0 + timedelta(days=3)) == [D0 + timedelta(days=3)]


# --------------------------------------------------------------------------------------- sample mode
def test_sample_mode_uses_only_sample_and_live_mode_uses_sample_only_where_allowed():
    real = Counter()
    gw = cap("sample", adapters_sample.groundwater_level, Tier.SAMPLE, "sample", variable="groundwater.level")
    wx = cap("sample", Counter(), Tier.SAMPLE, "sample")
    sample_hub = hub(cap("fmi", real), wx, gw, mode="sample")
    assert sample_hub.get("weather.daily", *JOKIOINEN, D0, D1).flags == ["sample"] and real.calls == 0
    live = hub(cap("fmi", Counter(fail=True)), wx, gw)
    weather = live.get("weather.daily", *JOKIOINEN, D0, D1)
    assert weather.status == "unavailable"  # no silent synthetic weather in live mode
    ground = live.get("groundwater.level", *JOKIOINEN, today=D1)
    assert ground.ok and "sample" in ground.flags and ground.confidence == 0
    assert any(w["code"] == "not_connected" for w in ground.warnings)


# --------------------------------------------------------------------------------------------- cache
class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_cache_hit_then_stale_copy_when_everything_fails():
    clock = Clock()
    p = Counter()
    h = hub(cap("fmi", p, ttl_s=60), cache=AnswerCache(directory="", clock=clock))
    a = h.get("weather.daily", 60.81, 23.49, D0, D1)
    b = h.get("weather.daily", 60.8101, 23.4901, D0, D1)  # same field, a few metres away
    assert p.calls == 1 and b.attempts[0].outcome == "cache" and b.provenance[0]["cache"]["hit"] is True
    b.data[0]["rain"] = -1  # callers may mutate answers; the cache must not change
    assert h.get("weather.daily", *JOKIOINEN, D0, D1).data[0]["rain"] == 1.0
    clock.t += 120
    p.fail = True
    c = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert c.ok and "stale_cache" in c.flags and c.attempts[-1].outcome == "stale" and a.ok


def test_disk_cache_survives_a_restart(tmp_path):
    p = Counter()
    hub(cap("fmi", p), cache=AnswerCache(directory=str(tmp_path))).get("weather.daily", *JOKIOINEN, D0, D1)
    again = hub(cap("fmi", p), cache=AnswerCache(directory=str(tmp_path))).get("weather.daily", *JOKIOINEN, D0, D1)
    assert p.calls == 1 and again.attempts[0].outcome == "cache"


def test_corrupt_cache_file_is_dropped(tmp_path):
    cache = AnswerCache(directory=str(tmp_path))
    (tmp_path / "abc.pkl").write_bytes(b"not a pickle")
    assert cache.get("abc") is None and not (tmp_path / "abc.pkl").exists()


# -------------------------------------------------------------------------------- resilience pieces
def test_circuit_breaker_rests_a_dead_provider():
    dead, backup = Counter(fail=True), Counter()
    h = hub(cap("fmi", dead), cap("era5", backup, Tier.EUROPEAN), breaker_threshold=2, breaker_cooldown_s=60)
    for day in range(4):  # different queries so the cache does not answer
        h.get("weather.daily", *JOKIOINEN, D0 + timedelta(days=day), D1 + timedelta(days=day))
    assert dead.calls == 2 and backup.calls == 4
    assert h.health()["providers"]["fmi"]["state"] == "down"


def test_circuit_breaker_half_open_trial():
    clock = Clock()
    br = CircuitBreaker(threshold=1, cooldown_s=10, clock=clock)
    br.failure()
    assert br.state == "open" and not br.allow()
    clock.t += 11
    assert br.state == "half_open" and br.allow()
    br.failure()
    assert br.state == "open"
    clock.t += 11
    br.success()
    assert br.state == "closed"


def test_rate_limiter_waits_briefly_then_skips():
    clock = Clock()
    slept = []
    lim = RateLimiter(RateSpec(2, 10, max_wait_s=1), clock=clock, sleep=lambda s: (slept.append(s), setattr(clock, "t", clock.t + s)))
    assert lim.acquire() and lim.acquire()
    assert not lim.acquire() and slept == []  # next token is 5 s away: skip, do not block the request
    clock.t += 5
    assert lim.acquire()


def test_rate_limited_provider_is_skipped_in_favour_of_the_next():
    first, second = Counter(), Counter()
    h = hub(cap("statfi", first, rate=RateSpec(1, 3600, max_wait_s=0)), cap("other", second, Tier.EUROPEAN))
    h.get("weather.daily", *JOKIOINEN, D0, D1)
    ans = h.get("weather.daily", *JOKIOINEN, D0 + timedelta(days=1), D1 + timedelta(days=1))
    assert first.calls == 1 and ans.provider == "other" and "rate limit" in ans.attempts[0].reason


def test_bad_payload_type_is_an_error_not_a_crash():
    h = hub(cap("weird", lambda q: {"days": []}), cap("ok", Counter(), Tier.EUROPEAN))
    ans = h.get("weather.daily", *JOKIOINEN, D0, D1)
    assert ans.provider == "ok" and "expected Payload" in ans.attempts[0].reason


def test_debug_mode_puts_the_traceback_in_the_trail(monkeypatch):
    monkeypatch.setenv("FIELD_DEBUG", "1")
    ans = hub(cap("fmi", Counter(fail=True))).get("weather.daily", *JOKIOINEN, D0, D1)
    assert "Traceback" in ans.attempts[0].detail and "detail" in ans.attempts[0].as_dict()


def test_get_many_runs_in_parallel():
    def slow(q):
        time.sleep(0.2)
        return Payload(rows(q.start, q.end))
    h = hub(cap("a", slow), cap("b", slow, variable="weather.forecast"))
    started = time.perf_counter()
    out = h.get_many({"w": Query.make("weather.daily", *JOKIOINEN, D0, D1),
                      "f": Query.make("weather.forecast", *JOKIOINEN, D0, D1),
                      "bad": Query.make("weather.daily")})  # no location: reported, not raised
    assert time.perf_counter() - started < 0.35
    assert out["w"].ok and out["f"].ok and out["bad"].status == "unavailable"


def test_unknown_variable_fails_at_registration():
    with pytest.raises(KeyError, match="unknown variable"):
        hub(cap("x", Counter(), variable="weather.dailly"))


# ---------------------------------------------------------------------------------------- discovery
def test_connector_modules_declare_their_own_capabilities(tmp_path, monkeypatch):
    pkg = tmp_path / "fake_connectors"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "syke_gw.py").write_text(textwrap.dedent('''
        from data_sources.hub import Capability, Payload, Tier, Variable, register_variable
        register_variable(Variable("groundwater.areas", "Groundwater areas", "value"))
        def hub_capabilities():
            return [Capability("syke_gw", "groundwater.level", Tier.NATIONAL, "observed",
                               lambda q: Payload({"wells": [{"site": {"name": "Tube 1"}}]}))]
    '''))
    (pkg / "broken.py").write_text("def hub_capabilities():\n    raise RuntimeError('oops')\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    caps, problems = discover(("fake_connectors",))
    assert [c.provider for c in caps] == ["syke_gw"]
    assert problems[0]["module"] == "fake_connectors.broken" and "oops" in problems[0]["error"]
    h = hub(*caps, cap("sample", adapters_sample.groundwater_level, Tier.SAMPLE, "sample", variable="groundwater.level"))
    ans = h.get("groundwater.level", *JOKIOINEN)
    assert ans.provider == "syke_gw" and ans.flags == []
    sys.modules.pop("fake_connectors", None)


# ------------------------------------------------------------------------ real adapters on fixtures
def fake_get(text):
    def get(provider, url, params=None, **kw):
        return text
    return get


def test_fmi_adapter_on_fixture_with_station_meta(monkeypatch):
    monkeypatch.setattr(http, "get", fake_get((FIX / "fmi_daily_simple.xml").read_text()))
    h = hub(*[c for c in adapters_fi.capabilities() if c.provider == "fmi"])
    ans = h.get("weather.daily", 60.80, 23.49, date(2026, 7, 1), date(2026, 7, 3))
    assert ans.provider == "fmi" and ans.meta["station"]["network"] == "FMI"
    assert ans.status == "partial" and "incomplete" in ans.flags  # the fixture has a day without rain
    assert ans.provenance[0]["source"] == "FMI" and ans.data[0]["et0"] > 0


def test_syke_adapter_through_injected_connector():
    from data_sources.tests.test_fi_national import syke_conn
    conn, _ = syke_conn()
    caps = adapters_fi.capabilities(connector=lambda name, factory: conn)
    h = hub(*[c for c in caps if c.variable == "hydrology.discharge"])
    ans = h.get("hydrology.discharge", 64.81, 25.41, date(2026, 5, 1), date(2026, 5, 3))
    assert ans.ok and ans.data["station"]["id"] == 1001 and ans.data["unit"] == "m3/s"
    assert [v["value"] for v in ans.data["values"]] == [42.5, None, 38.0]


def test_default_hub_catalogue_lists_every_connector():
    h = default_hub("live", True)
    providers = set(h.providers())
    assert {"fmi", "gtk", "mml", "syke", "ruokavirasto", "traficom", "luke", "statfi",
            "era5land", "ecmwf_open", "agri4cast", "soilgrids", "lucas_soil", "cdse", "eurostat"} <= providers
    chain = [s["provider"] for s in next(v for v in h.describe() if v["variable"] == "weather.daily")["sources"]]
    assert chain.index("fmi") < chain.index("era5land") < chain.index("sample")
    health = h.health()
    assert health["providers"]["cdse"]["state"] == "not_ready" and health["problems"] == []


def test_sample_hub_works_offline_for_every_point_variable():
    h = default_hub("sample")
    for v in ("weather.daily", "weather.forecast", "soil.class", "climate.monthly", "groundwater.level",
              "context.areas", "drought.index"):
        ans = h.get(v, *JOKIOINEN, D0, D1, today=D1)
        assert ans.ok and ans.flags == ["sample"], v
    assert region.covered(*JOKIOINEN)


def test_gtk_answer_names_the_map_scale_it_used(monkeypatch):
    from data_sources.fi import gtk
    monkeypatch.setattr(gtk, "soil_at", lambda la, lo: {"gtkName": "Hieno hieta", "soilClass": "fine_fine_sand",
                                                        "layer": "Rajapinnat_GTK_Maapera_WFS:maapera_20k_maalajit"})
    h = hub(*[c for c in adapters_fi.capabilities() if c.provider == "gtk"])
    ans = h.get("soil.class", *JOKIOINEN)
    assert "1:20 000" in ans.data["basis"] and ans.warnings == []
    assert ans.confidence == pytest.approx(0.85 * 0.85, abs=1e-3)  # finer map, higher confidence than the 1:200 000 default


def test_round_two_capabilities_are_registered():
    h = default_hub("live", True)
    chain = {v["variable"]: [s["provider"] for s in v["sources"]] for v in h.describe()}
    assert chain["climate.monthly"][:2] == ["fmi", "era5land"]
    assert chain["weather.daily"].index("openmeteo") > chain["weather.daily"].index("fmi")
    assert chain["weather.radiation"] == ["fmi", "cams"] and "glofas" in chain["hydrology.discharge_forecast"]
