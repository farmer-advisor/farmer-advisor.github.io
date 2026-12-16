from datetime import date, timedelta

import numpy as np
import pytest

from fieldwater.advisor import compare, prepare, recommend
from fieldwater.balance import step
from fieldwater.domain import DayWeather, FieldConfig, NeedsInput, Options, Refused, SoilProfile, WettedEvent
from fieldwater.evapotranspiration import reference_et, wind_at_2m
from fieldwater.receipts import intact, seal

TODAY = date(2026, 3, 20)
SOIL = SoilProfile(awc_mm_per_mm=0.10, root_depth_mm=300, field_capacity_pct=15, hydrologic_group="A")
WET = [WettedEvent(kind="wetted", date=TODAY - timedelta(days=5))]


def config(**irrigation):
    return FieldConfig(location={"lat": 28, "lon": -82}, crop="snap_bean", plantingDate=date(2026, 2, 1),
                       irrigation={"system": "drip", "applicationRate": {"value": 3, "unit": "mm/h"}, **irrigation})


def weather(start, days, rain=0.0):
    return [DayWeather(date=start + timedelta(days=i), et0_mm=4, rain_mm=rain, pop_pct=80 if rain else 0)
            for i in range(days)]


def prepared(cfg=None, events=WET, rain=0.0):
    return prepare(cfg or config(), events, SOIL, weather(TODAY - timedelta(days=10), 10),
                   weather(TODAY, 7, rain), TODAY, Options())


def test_reference_et_matches_fao56_example_18():
    value = reference_et(tmax=21.5, tmin=12.3, rhmax=84, rhmin=63, u2=wind_at_2m(2.78, 10), rs=22.07,
                         lat=50.8, elevation_m=100, day=date(2015, 7, 6))
    assert value == pytest.approx(3.9, abs=0.05)


def test_water_is_conserved():
    for dep, rain, irr in [(10, 0, 5), (2, 60, 0), (12, 8, 30), (0, 0, 0)]:
        r = step(dep, 30.0, 13.5, rain, irr, 4.0, 67)
        gained = rain + irr - r["runoff"] - r["etc"] - r["drainage"]
        assert dep - r["depletion"] == pytest.approx(gained)


def test_plan_keeps_the_crop_out_of_stress():
    p = prepared()
    dep = p.depletion
    for i, row in enumerate(recommend(p, Options())["plan"]):
        dep = float(step(dep, p.taw, p.raw, p.rain[i], row["netMm"], p.etc[i], p.cn)["depletion"])
        assert dep <= p.raw + 0.05


def test_plan_respects_blocked_days_and_hours():
    p = prepared(config(blockedWeekdays=[0, 3], maxHoursPerDay=2))
    plan = recommend(p, Options())["plan"]
    assert any(r["blocked"] for r in plan)
    assert all(r["netMm"] == 0 for r in plan if r["blocked"])
    assert all(r["durationHours"] <= 2 + 1e-9 for r in plan)


def test_rain_reduces_irrigation():
    dry = sum(r["grossMm"] for r in recommend(prepared(), Options())["plan"])
    wet = sum(r["grossMm"] for r in recommend(prepared(rain=6), Options())["plan"])
    assert wet < dry


def test_unknown_start_and_unsupported_system():
    with pytest.raises(NeedsInput):
        prepared(events=[])
    with pytest.raises(Refused):
        prepared(config(system="seepage"))


def test_scenarios_share_weather_and_show_the_change():
    rows = compare(prepared(), [{"kind": "scale_irrigation", "factor": 1}, {"kind": "scale_irrigation", "factor": 0}],
                   Options())
    assert rows[0]["depletionMedian"] == rows[1]["depletionMedian"]
    assert rows[2]["waterAppliedMm"] == 0 and rows[2]["stressDaysMedian"] > rows[0]["stressDaysMedian"]


def test_receipt_detects_a_change():
    r = seal({"a": 1}, {"b": np.pi}, [], [])
    assert intact(r)
    r["body"]["inputs"]["a"] = 2
    assert not intact(r)
