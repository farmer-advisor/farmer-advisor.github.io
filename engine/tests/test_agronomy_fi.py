"""Finnish knowledge base: data integrity, queries and Nitrates Decree checks."""
from datetime import date

import pytest

from fieldwater import agronomy_fi as kb
from fieldwater.evapotranspiration import CROPS


def test_loads_and_cross_references_resolve():
    base = kb.load()
    assert len(base.crops) >= 9 and set(base.zones) == set(kb.ZONE_IDS)
    assert kb._check_refs(base) == []


def test_engine_crop_names_exist_in_engine():
    for crop in kb.load().crops.values():
        if crop.engine_crop:
            assert crop.engine_crop in CROPS, crop.id


def test_every_checked_source_has_url():
    for s in kb.load().sources.values():
        if s.status == "checked":
            assert s.url and s.url.startswith("https://"), s.id


def test_cases_have_sources_and_facts():
    for case in kb.load().cases:
        assert case.facts and case.sources, case.id


def test_zone_bands_are_contiguous():
    zones = kb.load().zones
    for a, b in zip(kb.ZONE_IDS, kb.ZONE_IDS[1:]):
        assert zones[a].lat_band[1] == zones[b].lat_band[0]


@pytest.mark.parametrize("lat,zone", [(60.2, "I"), (61.5, "II"), (62.2, "III"), (65.0, "V"), (68.0, "VI")])
def test_zone_for_latitude(lat, zone):
    assert kb.zone_for_latitude(lat).id == zone


def test_zone_outside_finland():
    with pytest.raises(ValueError):
        kb.zone_for_latitude(40.0)


def test_calendar_shifts_spring_crops_north():
    south = kb.crop_calendar("spring_barley", "I", 2027)
    north = kb.crop_calendar("spring_barley", "V", 2027)
    assert south["sow"][0] == "2027-05-01" and north["sow"][0] > south["sow"][0]
    assert north["suited"] and not kb.crop_calendar("spring_wheat", "V", 2027)["suited"]


def test_winter_crop_harvest_is_next_year():
    cal = kb.crop_calendar("winter_rye", "II", 2026)
    assert cal["sow"][0].startswith("2026-08") and cal["harvest"][0].startswith("2027-")


def test_crop_lookup_by_finnish_name():
    assert kb.get_crop("kaura").id == "oats"
    with pytest.raises(KeyError):
        kb.get_crop("maize")


def test_pests_for_month():
    july = {p.id for p in kb.pests_for("potato", 7)}
    assert "late_blight" in july and "colorado_potato_beetle" in july
    assert not {p.id for p in kb.pests_for("potato", 1)} & {"late_blight"}


def test_rule_windows_wrap_new_year():
    assert "nd_no_spreading_winter" in {r.id for r in kb.rules_active_on(date(2027, 1, 15))}
    assert "nd_no_spreading_winter" in {r.id for r in kb.rules_active_on(date(2026, 11, 2))}
    assert "nd_no_spreading_winter" not in {r.id for r in kb.rules_active_on(date(2026, 5, 10))}


def test_fertiliser_ok_in_spring():
    r = kb.check_fertiliser_plan(kind="manure", day=date(2027, 5, 10), crop_id="spring_barley",
                                 soluble_n_kg_ha=90, manure_total_n_kg_ha=120)
    assert r["allowed"] and r["problems"] == []


def test_fertiliser_winter_ban_and_frozen_ground():
    r = kb.check_fertiliser_plan(kind="manure", day=date(2026, 12, 1), crop_id="grass_silage",
                                 soluble_n_kg_ha=30, ground=["frozen_soil"])
    rules = {p["rule"] for p in r["problems"]}
    assert not r["allowed"] and {"nd_no_spreading_winter", "nd_no_frozen_ground"} <= rules


def test_fertiliser_caps():
    r = kb.check_fertiliser_plan(kind="manure", day=date(2027, 5, 10), crop_id="oats", soluble_n_kg_ha=130,
                                 soil="organic_soil", manure_total_n_kg_ha=200, distance_to_water_m=3)
    rules = [p["rule"] for p in r["problems"]]
    assert rules.count("nd_manure_n_cap") == 2 and "nd_water_buffer" in rules  # 170 total N and 120 soluble cap


def test_autumn_limit_only_for_organic():
    organic = kb.check_fertiliser_plan(kind="manure", day=date(2026, 9, 20), crop_id="winter_rye", soluble_n_kg_ha=50)
    mineral = kb.check_fertiliser_plan(kind="mineral_fertiliser", day=date(2026, 9, 20), crop_id="winter_rye",
                                       soluble_n_kg_ha=50)
    assert "nd_autumn_n_cap" in {p["rule"] for p in organic["problems"]} and mineral["allowed"]


def test_negative_n_rejected():
    with pytest.raises(ValueError):
        kb.check_fertiliser_plan(kind="manure", day=date(2027, 5, 1), crop_id="oats", soluble_n_kg_ha=-1)


def test_ets_progress():
    r = kb.ets_progress("spring_barley", 500, zone_id="V")
    assert r["known"] and 0 < r["fraction"] < 1 and r["tightSeason"]
    assert not kb.ets_progress("winter_rye", 500)["known"]


def test_broken_reference_is_reported(monkeypatch):
    original = kb._read

    def bad(name):
        data = original(name)
        if name == "case_studies.json":
            data["cases"][0]["sources"] = ["no_such_source"]
        return data
    monkeypatch.setattr(kb, "_read", bad)
    kb.load.cache_clear()
    try:
        with pytest.raises(kb.KnowledgeError, match="no_such_source"):
            kb.load()
    finally:
        monkeypatch.undo()
        kb.load.cache_clear()
