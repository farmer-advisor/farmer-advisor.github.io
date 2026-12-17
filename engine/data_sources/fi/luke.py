"""Natural Resources Institute Finland (Luke) statistics, through its PxWeb API.

What it gives the advisor: regional yield levels per crop (to sanity-check a farmer's expected yield and to
scale crop water use), yield forecasts during the season, and irrigation statistics by region.

Endpoint  https://statdb.luke.fi/PxWeb/api/v1/{en|fi|sv}/LUKE/   (checked 2026-12-17)
Licence   CC BY 4.0. Credit "Source: Natural Resources Institute Finland (Luke)".
Tables    maa/sattil/0200_sattil.px  Yield of the main crops by region (latest two years)
          maa/sattil/0100_sattil.px  Yield of the main crops by region, 2023-24
          maa/sattil/0500_sattil.px  Crop production forecast
          maa/vilhoi/0300_vilhoi.px  Irrigated field and horticultural area by region
          maa/vilhoi/1300_vilhoi.px  Irrigation methods by region
Variables of 0200_sattil.px: A (year), MK (region: SSS whole country, MK01..MK21), INFO (measure),
TUOTT (production method), LJ (species). Measure and species codes are looked up by their text at run time,
because Luke renumbers them between releases.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from ._shared import CC_BY_4, ConnectorError, Licence, Provenance, SourceResult, Transport, default_transport, guarded
from .pxweb import PxTable, PxWebClient

BASE = "https://statdb.luke.fi/PxWeb/api/v1/{lang}/LUKE/"
LICENCE = Licence("CC BY 4.0", CC_BY_4, "Source: Natural Resources Institute Finland (Luke)")
YIELD_TABLES = ("maa/sattil/0200_sattil.px", "maa/sattil/0100_sattil.px")
FORECAST_TABLE = "maa/sattil/0500_sattil.px"
IRRIGATED_AREA_TABLE = "maa/vilhoi/0300_vilhoi.px"
IRRIGATION_METHOD_TABLE = "maa/vilhoi/1300_vilhoi.px"

# Maakunta (region) codes used by Luke and Statistics Finland. 03 and 20 are retired codes.
REGIONS = {
    "SSS": "Whole country", "MK01": "Uusimaa", "MK02": "Varsinais-Suomi", "MK04": "Satakunta",
    "MK05": "Kanta-Häme", "MK06": "Pirkanmaa", "MK07": "Päijät-Häme", "MK08": "Kymenlaakso",
    "MK09": "Etelä-Karjala", "MK10": "Etelä-Savo", "MK11": "Pohjois-Savo", "MK12": "Pohjois-Karjala",
    "MK13": "Keski-Suomi", "MK14": "Etelä-Pohjanmaa", "MK15": "Pohjanmaa", "MK16": "Keski-Pohjanmaa",
    "MK17": "Pohjois-Pohjanmaa", "MK18": "Kainuu", "MK19": "Lappi", "MK21": "Ahvenanmaa",
}

# Text fragments that identify measures in the English table (lower case).
MEASURE_HINTS = {
    "yield_kg_per_ha": ("per hectare", "kg/ha"),
    "total_million_kg": ("million kg",),
    "area_1000_ha": ("area",),
    "relative_se_pct": ("standard error",),
}


def region_code(name_or_code: str) -> str:
    """Accept 'MK17', '17', 'Pohjois-Pohjanmaa' or 'pohjois-pohjanmaa'."""
    s = name_or_code.strip()
    if s.upper() in REGIONS:
        return s.upper()
    if s.isdigit():
        code = f"MK{int(s):02d}"
        if code in REGIONS:
            return code
    for code, name in REGIONS.items():
        if name.casefold() == s.casefold():
            return code
    raise ValueError(f"unknown region {name_or_code!r}; use one of {sorted(REGIONS)}")


@dataclass
class CropYield:
    year: int
    regionCode: str
    region: str
    cropCode: str
    crop: str
    productionMethod: str
    yieldKgPerHa: Optional[float]
    totalMillionKg: Optional[float]
    areaThousandHa: Optional[float]
    relativeSePct: Optional[float]


def _find_values(table: PxTable, code: str, wanted: Iterable[str] | None) -> list[str]:
    """Match wanted labels or codes against a variable, case-insensitively, by code, exact text or substring."""
    var = table.variable(code)
    if wanted is None:
        return list(var.values)
    out: list[str] = []
    for w in wanted:
        wl = w.casefold()
        hits = [v for v, t in zip(var.values, var.valueTexts) if v.casefold() == wl or t.casefold() == wl]
        if not hits:
            hits = [v for v, t in zip(var.values, var.valueTexts) if wl in t.casefold()]
        if not hits:
            raise ConnectorError("luke", f"{w!r} not found in {code}", url=table.url,
                                 hint=f"Some options: {var.valueTexts[:15]}")
        out.extend(h for h in hits if h not in out)
    return out


def _measure_codes(table: PxTable) -> dict[str, str]:
    var = table.variable("INFO")
    found: dict[str, str] = {}
    for key, hints in MEASURE_HINTS.items():
        for v, t in zip(var.values, var.valueTexts):
            if any(h in t.casefold() for h in hints) and key not in found:
                if "potential" in t.casefold() or (key == "total_million_kg" and "per hectare" in t.casefold()):
                    continue
                found[key] = v
    return found


class LukeConnector:
    def __init__(self, transport: Transport | None = None, lang: str = "en"):
        self.lang = lang
        self.px = PxWebClient(BASE.format(lang=lang), transport or default_transport("luke"), "luke")

    # ------------------------------------------------------------------ generic access
    def table(self, path: str, selection: dict) -> SourceResult[list[dict]]:
        """Any Luke table. Returns rows as plain dicts; use for tables without a typed helper."""
        def run():
            table, rows, payload = self.px.query(path, selection)
            data = [{"key": r.key, "labels": r.labels, "values": r.values} for r in rows]
            prov = Provenance.build(LICENCE, source="Luke", dataset=table.title or path, url=table.url,
                                    payload=payload)
            return SourceResult(data, prov)
        return guarded("luke", run)

    # ------------------------------------------------------------------ crop yields
    def crop_yields(self, region: str = "SSS", crops: Iterable[str] | None = None,
                    years: Iterable[int] | None = None, method: str = "total") -> SourceResult[list[CropYield]]:
        """Regional yield statistics. ``crops`` accepts English names like 'spring wheat' or Luke codes."""
        def run():
            reg = region_code(region)
            for path in YIELD_TABLES:  # newest table first, then the 2023-24 one for older years
                table = self.px.metadata(path)
                year_var = table.variable("A")
                want_years = [str(y) for y in years] if years else year_var.values[-1:]
                want_years = [y for y in want_years if y in year_var.values]
                if not want_years:
                    continue  # this table does not cover the years asked for; try the older one
                measures = _measure_codes(table)
                if "yield_kg_per_ha" not in measures:
                    raise ConnectorError("luke", "cannot find the 'yield per hectare' measure", url=table.url)
                selection = {"A": want_years, "MK": [reg], "INFO": list(measures.values()),
                             "TUOTT": _find_values(table, "TUOTT", [method]),
                             "LJ": _find_values(table, "LJ", list(crops) if crops else None)}
                table, rows, payload = self.px.query(path, selection, table=table)
                return SourceResult(_pivot(rows, measures), Provenance.build(
                    LICENCE, source="Luke", dataset=table.title or path, url=table.url, payload=payload,
                    notes=["Regional averages, not a forecast for one field."]))
            raise ConnectorError("luke", f"no yield table covers years {list(years or [])}",
                                 url=self.px.table_url(YIELD_TABLES[0]))
        return guarded("luke", run)


def _pivot(rows, measures: dict[str, str]) -> list[CropYield]:
    """PxWeb returns one row per measure. Fold the measures of one (year, region, crop, method) together."""
    by_code = {v: k for k, v in measures.items()}
    groups: dict[tuple, dict] = {}
    for r in rows:
        k = (r.key["A"], r.key["MK"], r.key["LJ"], r.key["TUOTT"])
        g = groups.setdefault(k, {"labels": r.labels, "vals": {}})
        value = next(iter(r.values.values()), None)
        g["vals"][by_code.get(r.key["INFO"], r.key["INFO"])] = value
    out = []
    for (year, mk, lj, tuott), g in groups.items():
        v = g["vals"]
        out.append(CropYield(year=int(year), regionCode=mk, region=g["labels"].get("MK", REGIONS.get(mk, mk)),
                             cropCode=lj, crop=g["labels"].get("LJ", lj), productionMethod=g["labels"].get("TUOTT", tuott),
                             yieldKgPerHa=v.get("yield_kg_per_ha"), totalMillionKg=v.get("total_million_kg"),
                             areaThousandHa=v.get("area_1000_ha"), relativeSePct=v.get("relative_se_pct")))
    return sorted(out, key=lambda c: (c.year, c.cropCode))
