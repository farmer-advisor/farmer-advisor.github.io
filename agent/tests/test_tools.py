"""Stage 1 and 2 checks. No AI is involved."""
import copy
import json
import logging
import re
from datetime import date
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from services import LocalServices

from agent.contract import Tool, ToolInput, ToolResult
from agent.registry import Registry
from agent.tools import build_registry

SPEC = Path(__file__).parents[2] / "spec/agent"
CONTRACT = Draft202012Validator(json.loads((SPEC / "schemas/tool-result.schema.json").read_text()))
TODAY = date(2026, 7, 15)
FIELD = {"location": {"lat": 60.81, "lon": 23.49}, "crop": "potato", "plantingDate": "2026-05-20",
         "irrigation": {"system": "drip", "applicationRate": {"value": 3, "unit": "mm/h"}}}
WET = {"kind": "wetted", "date": "2026-07-11"}


@pytest.fixture
def services():
    return LocalServices(today=lambda: TODAY)


@pytest.fixture
def call(services):
    registry = build_registry(services)

    def run(name, **arguments):
        result = registry.run(name, arguments).model_dump()
        CONTRACT.validate(result)  # every result, good or bad, keeps the contract
        return result
    return run


def advise(call, field=None, records=(WET,)):
    return call("generate_irrigation_advice", field=field if field is not None else FIELD, records=list(records))


def changed(**top):
    f = copy.deepcopy(FIELD)
    f.update(top)
    return f


def test_documented_examples_run(services):
    registry = build_registry(services)
    for name in registry.tools:
        page = next((SPEC / "tools").glob(f"*-{name.replace('_', '-')}.md")).read_text()
        example = json.loads(re.search(r"```json\n(.*?)```", page, re.S).group(1))
        expected = {"explain_scientific_result": "needs_input"}.get(name, "ok")
        assert registry.run(name, example).status == expected, name


def test_search(call):
    assert call("search_location", query="jokio")["data"]["places"][0]["label"] == "Jokioinen, Kanta-Häme"
    assert "which one" in call("search_location", query="Pohjanmaa")["summary"]
    assert call("search_location", query="Miami")["status"] == "needs_input"


def test_overview_survives_a_failed_provider(call, services, monkeypatch):
    full = call("get_field_environment", lat=60.81, lon=23.49)
    assert full["status"] == "ok" and len(full["data"]["values"]) == 6
    assert all(s["kind"] and s["basis"] for s in full["data"]["statements"])
    sections = services.explorer_sections(60.81, 23.49)
    monkeypatch.setattr(services, "explorer_sections", lambda *_: {**sections, "forecast": lambda: 1 / 0})
    part = call("get_field_environment", lat=60.81, lon=23.49)
    assert part["status"] == "partial" and "forecast" not in part["data"]["values"]
    monkeypatch.setattr(services, "explorer_sections", lambda *_: {"soil": lambda: 1 / 0})
    assert call("get_field_environment", lat=60.81, lon=23.49)["status"] == "error"
    assert call("get_field_environment", lat=28.1, lon=-81.7)["status"] == "refused"


def test_advice_then_explain_then_tamper(call, services):
    r = advise(call)
    assert r["status"] == "ok" and r["receiptId"] and len(r["data"]["plan"]) == 7
    e = call("explain_scientific_result", receiptId=r["receiptId"])
    assert e["data"]["intact"] and e["data"]["inputs"]["field"]["crop"] == "potato"
    services.receipts[r["receiptId"]]["body"]["result"]["decision"]["grossMm"] = 99
    assert call("explain_scientific_result", receiptId=r["receiptId"])["status"] == "refused"


def test_everything_missing_is_asked_once(call):
    r = advise(call, field={"location": FIELD["location"]}, records=[])
    assert [m["field"] for m in r["missingInputs"]] == ["field.crop", "field.plantingDate", "field.irrigation", "records"]
    assert advise(call, records=[])["missingInputs"][0]["field"] == "records"


@pytest.mark.parametrize("field", [
    changed(crop="tomato"), changed(irrigation={"system": "seepage"}), changed(soil={"shallowWaterTable": True}),
    changed(location={"lat": 59.33, "lon": 18.07}), {"irrigation": {"system": "seepage"}}])
def test_out_of_scope_is_refused_without_an_amount(call, field):
    r = advise(call, field=field, records=[])
    assert r["status"] == "refused" and r["data"] is None and not r["missingInputs"]


def test_planned_irrigation_is_rejected(call):
    r = advise(call, records=[WET, {"kind": "irrigation", "date": "2026-07-16", "depth": {"value": 0.5, "unit": "in"}}])
    assert r["status"] == "needs_input" and "future" in r["summary"]


def test_irrigation_done_today_is_counted(call):
    dry = [{"kind": "soil_moisture", "date": "2026-07-14", "vwcPct": 7, "depth": {"value": 150, "unit": "mm"}}]
    before = advise(call, records=dry)
    amount = before["data"]["decision"]["grossMm"]
    assert before["data"]["decision"]["action"] == "irrigate"
    after = advise(call, records=[*dry, {"kind": "irrigation", "date": "2026-07-15", "depth": {"value": amount, "unit": "mm"}}])
    assert after["data"]["decision"]["action"] != "irrigate"


def test_other_records_from_today_raise_a_warning(call):
    r = advise(call, records=[WET, {"kind": "rain", "date": "2026-07-15", "depth": {"value": 5, "unit": "mm"}}])
    assert "record_today_not_used" in [w["code"] for w in r["warnings"]]


def test_summary_uses_the_growers_unit(call):
    dry = {"kind": "soil_moisture", "date": "2026-07-14", "vwcPct": 5, "depth": {"value": 6, "unit": "in"}}
    inches = changed(irrigation={"system": "drip", "applicationRate": {"value": 0.1, "unit": "in/h"}})
    r = advise(call, field=inches, records=[dry])
    assert f"{r['data']['decision']['grossMm'] / 25.4:.2f} in" in r["summary"]
    no_rate = advise(call, field=changed(irrigation={"system": "drip"}), records=[dry])
    assert no_rate["data"]["decision"]["durationHours"] is None and "run time" not in no_rate["summary"]


def test_scenarios(call):
    def compare(*s):
        return call("compare_irrigation_scenarios", field=FIELD, records=[WET], scenarios=list(s))
    r = compare({"kind": "delay", "days": 2}, {"kind": "scale_irrigation", "factor": 1},
                {"kind": "rain_event", "dayOffset": 1, "depth": {"value": 1, "unit": "in"}}, {"kind": "no_forecast_rain"},
                {"kind": "change_system", "system": "center_pivot", "efficiencyPct": 80})
    assert r["status"] == "ok" and r["receiptId"] and len(r["data"]["scenarios"]) == 5
    base, same = r["data"]["baseline"], r["data"]["scenarios"][1]
    assert same["depletionMedian"] == base["depletionMedian"] and same["label"] == "Same amount"
    assert compare({"kind": "delay", "days": 9})["status"] == "needs_input"
    assert compare({"kind": "yield"})["status"] == "error"


def test_waiting_on_a_dry_field_shows_its_cost(call):
    """Medians of whole days can tie, so the summary must use averages."""
    dry = {"kind": "soil_moisture", "date": "2026-07-14", "vwcPct": 7, "depth": {"value": 150, "unit": "mm"}}
    r = call("compare_irrigation_scenarios", field=FIELD, records=[dry], scenarios=[{"kind": "delay", "days": 2}])
    base, wait = r["data"]["baseline"], r["data"]["scenarios"][0]
    assert wait["stressDaysMean"] > base["stressDaysMean"] and wait["lowestKsMedian"] < base["lowestKsMedian"]
    assert f"{wait['stressDaysMean']:.1f} stress days" in r["summary"]


def test_bad_calls_come_back_to_the_ai(call):
    assert call("nope")["warnings"][0]["code"] == "unknown_tool"
    assert call("search_location", query="Jokioinen", extra=1)["warnings"][0]["code"] == "invalid_call"


class FakeTool(Tool):
    name, title, description = "fake", "Fake", "Fake"

    class Input(ToolInput):
        note: str

    def __init__(self, level, action):
        self.level, self.action = level, action

    def run(self, args, services):
        return self.action()


def test_changes_need_confirmation(services):
    done = []
    registry = Registry(services, [FakeTool("save", lambda: done.append(1) or ToolResult(status="ok", summary="Saved"))])
    assert registry.run("fake", {"note": "x"}).missingInputs[0].field == "confirmation" and not done
    assert registry.run("fake", {"note": "x", "confirmed": True}).status == "error" and not done  # the AI cannot confirm
    assert registry.run("fake", {"note": "x"}, confirmed=True).status == "ok" and done


@pytest.mark.parametrize("action", [lambda: 1 / 0, lambda: ToolResult(status="ok", summary="", data={"mm": float("nan")})])
def test_failures_hide_details_and_logs_hide_values(services, caplog, monkeypatch, action):
    monkeypatch.delenv("FIELD_DEBUG", raising=False)
    with caplog.at_level(logging.DEBUG):
        r = Registry(services, [FakeTool("read", action)]).run("fake", {"note": "secret-phone"})
    assert r.status == "error" and "Zero" not in r.summary
    assert "note" in caplog.text and "secret-phone" not in caplog.text
    monkeypatch.setenv("FIELD_DEBUG", "1")
    assert "Error" in Registry(services, [FakeTool("read", action)]).run("fake", {"note": "x"}).summary


def test_frost_and_season(call):
    r = call("check_frost_and_season", lat=60.81, lon=23.49, crop="strawberry")
    assert r["status"] == "ok" and r["data"]["effectiveTemperatureSumDegC"] > 0
    assert r["data"]["frostDamageC"] == -1.0 and "sample" in [w["code"] for w in r["warnings"]]
    assert call("check_frost_and_season", lat=59.33, lon=18.07)["status"] == "refused"
    assert call("check_frost_and_season", lat=60.81, lon=23.49, crop="banana")["status"] in ("needs_input", "error")


def test_outside_the_season_is_refused(services):
    services.today = lambda: date(2026, 12, 15)
    r = build_registry(services).run("generate_irrigation_advice", {"field": FIELD, "records": [WET]})
    assert r.status == "refused" and "April" in r.summary


def test_unknown_soil_in_live_mode_asks_for_the_soil_test_class(services, monkeypatch):
    monkeypatch.setattr(services.source, "soil", lambda lat, lon: {"soilClass": None, "basis": "", "provenance": [], "warnings": []})
    r = build_registry(services).run("generate_irrigation_advice", {"field": FIELD, "records": [WET]})
    assert r.status == "needs_input" and r.missingInputs[0].field == "field.soil.soilClass"
    with_class = {**FIELD, "soil": {"soilClass": "clay"}}
    assert build_registry(services).run("generate_irrigation_advice", {"field": with_class, "records": [WET]}).status == "ok"


def test_crop_guidance_by_latitude(call):
    r = call("get_crop_guidance", crop="oats", lat=62.2, on="2026-07-10")
    assert r["status"] == "ok" and r["data"]["calendar"]["zone"] == "III"
    assert {p["id"] for p in r["data"]["pests"]} >= {"fusarium_mycotoxins"}
    assert r["data"]["sources"] and any(w["code"] == "zone_from_latitude" for w in r["warnings"])


def test_crop_guidance_needs_zone(call):
    assert call("get_crop_guidance", crop="potato")["status"] == "needs_input"


def test_crop_guidance_unsuited_zone(call):
    r = call("get_crop_guidance", crop="spring_wheat", zone="V")
    assert any(w["code"] == "zone_unsuited" for w in r["warnings"])


def test_fertiliser_plan_flags_winter_ban(call):
    r = call("check_fertiliser_plan", kind="manure", on="2026-12-01", crop="grass_silage", solubleNKgHa=30)
    assert r["status"] == "ok" and r["data"]["allowed"] is False


def test_fertiliser_plan_refuses_pesticide(call):
    r = call("check_fertiliser_plan", kind="plant_protection_product", on="2026-06-01", crop="oats", solubleNKgHa=0)
    assert r["status"] == "refused"


def test_field_data_tool_reports_source_and_quality(call):
    r = call("get_field_data", variable="weather.daily", lat=60.81, lon=23.49)
    assert r["status"] == "ok" and r["data"]["quality"]["provider"] == "sample"
    assert len(r["data"]["data"]) == 30 and "sample" in r["summary"]
    assert call("get_field_data", variable="soil.class")["status"] == "refused"
    assert call("get_field_data", variable="weather.daily", lat=59.33, lon=18.07)["status"] == "refused"


def test_data_sources_tool_lists_chains(call):
    r = call("check_data_sources", variable="weather.daily")
    chain = [s["provider"] for s in r["data"]["chains"][0]["chain"]]
    assert chain[0] == "fmi" and "era5land" in chain and chain[-1] == "sample"
