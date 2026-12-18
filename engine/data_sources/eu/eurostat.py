"""Eurostat agricultural statistics through the dissemination API (JSON-stat 2.0).

Analogy: a JSON-stat cube is a spreadsheet folded into one long list of numbers. `size` gives the
length of each fold (dimension) and `value` is keyed by the position in the unfolded list; this
module unfolds it back into tidy rows like "FI1C, barley, yield, 2023 -> 3.9 t/ha".
"""
from __future__ import annotations

from itertools import product
from typing import Any, Iterable

from ._http import HttpClient, ProviderError, log
from .models import FINLAND_NUTS2, Provenance, SourceResult, StatRow

SOURCE = "eurostat"
BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"

# Crop codes used in the apro_cp* tables (Eurostat crop classification).
CROPS = {"C1100": "Common wheat and spelt", "C1300": "Barley", "C1500": "Oats and spring cereal mixtures",
         "C1200": "Rye and winter cereal mixtures", "I1110": "Rape and turnip rape seeds",
         "R1000": "Potatoes (including seed potatoes)", "G2000": "Temporary grasses and grazings",
         "P0000": "Dry pulses and protein crops"}
# strucpro codes: AR area (1000 ha), PR_HU_EU production (1000 t, EU standard humidity),
# YI_HU_EU yield (t/ha, EU standard humidity), MA main area (1000 ha).
STRUCPRO = {"AR": "Area (1000 ha)", "PR_HU_EU": "Production (1000 t)", "YI_HU_EU": "Yield (t/ha)",
            "MA": "Main area (1000 ha)"}


def jsonstat_to_rows(js: dict) -> list[StatRow]:
    """Unfold a JSON-stat 2.0 dataset. Missing cells stay None (adapter rule 4)."""
    if "error" in js:
        err = js["error"]
        raise ProviderError(SOURCE, f"eurostat: {err.get('status')} {err.get('label')}")
    if "warning" in js and "value" not in js:
        raise ProviderError(SOURCE, f"eurostat: {js['warning'].get('label')} (large query; retry later)",
                            retryable=True)
    try:
        ids, sizes, dims = js["id"], js["size"], js["dimension"]
    except KeyError as e:
        raise ProviderError(SOURCE, f"eurostat: not a JSON-stat dataset (missing {e})") from e

    def ordered(dim: str) -> list[str]:
        idx = dims[dim]["category"]["index"]
        if isinstance(idx, list):
            return idx
        return [k for k, _ in sorted(idx.items(), key=lambda kv: kv[1])]

    cats = [ordered(d) for d in ids]
    labels = {d: dims[d]["category"].get("label", {}) for d in ids}
    values, status = js.get("value", {}), js.get("status", {})
    if isinstance(values, list):
        values = {str(i): v for i, v in enumerate(values) if v is not None}
    if isinstance(status, list):
        status = {str(i): s for i, s in enumerate(status) if s}
    rows = []
    for flat, combo in enumerate(product(*cats)):
        v, st = values.get(str(flat)), status.get(str(flat))
        if v is None and st is None:
            continue
        rows.append(StatRow(dims=dict(zip(ids, combo)), labels={d: labels[d].get(c, c) for d, c in zip(ids, combo)},
                            value=None if v is None else float(v), status=st))
    expected = 1
    for s in sizes:
        expected *= s
    log.debug("eurostat: %d of %d cells present", len(rows), expected)
    return rows


class EurostatClient:
    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient(SOURCE, timeout=60)

    def query(self, dataset: str, filters: dict[str, str | Iterable[str]], lang: str = "EN") -> SourceResult:
        params: list[tuple[str, str]] = [("format", "JSON"), ("lang", lang)]
        for k, v in filters.items():
            for item in ([v] if isinstance(v, (str, int)) else v):
                params.append((k, str(item)))
        url = f"{BASE}/{dataset}"
        try:
            rows = jsonstat_to_rows(self.http.get_json(url, params=params))
            return SourceResult(data=[r.model_dump() for r in rows], provenance=[Provenance(
                source=SOURCE, dataset=dataset, url=url, license="Eurostat reuse policy (CC BY 4.0)",
                attribution="Source: Eurostat", notes=[f"filters {dict(filters)}"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())

    def regional_crops(self, crops: Iterable[str] = ("C1300", "C1500", "C1100", "I1110"),
                       regions: Iterable[str] = tuple(FINLAND_NUTS2), last_years: int = 10,
                       measures: Iterable[str] = ("AR", "YI_HU_EU", "PR_HU_EU")) -> SourceResult:
        """Area, yield and production of main Finnish field crops by NUTS 2 (dataset apro_cpnh1)."""
        return self.query("apro_cpnh1", {"crops": list(crops), "geo": list(regions), "strucpro": list(measures),
                                         "lastTimePeriod": str(last_years)})

    def national_crops(self, crops: Iterable[str] = tuple(CROPS), last_years: int = 10) -> SourceResult:
        """Finland-wide crop statistics (dataset apro_cpsh1)."""
        return self.query("apro_cpsh1", {"crops": list(crops), "geo": "FI",
                                         "strucpro": ["AR", "YI_HU_EU", "PR_HU_EU"], "lastTimePeriod": str(last_years)})


# Ready-made queries for Finland. Dataset codes from the Eurostat database (checked 2026-12).
PRESETS = {
    "crop_production_regions": ("apro_cpnh1", {"geo": list(FINLAND_NUTS2), "crops": ["C1300", "C1500", "C1100", "I1110"],
                                               "strucpro": ["AR", "YI_HU_EU", "PR_HU_EU"], "lastTimePeriod": "10"}),
    "crop_production_national": ("apro_cpsh1", {"geo": "FI", "strucpro": ["AR", "YI_HU_EU", "PR_HU_EU"],
                                                "lastTimePeriod": "10"}),
    "organic_area": ("org_cropar", {"geo": "FI", "lastTimePeriod": "10"}),
    "fertiliser_use": ("aei_fm_usefert", {"geo": "FI", "lastTimePeriod": "10"}),
    "crop_prices": ("apri_ap_crpouta", {"geo": "FI", "lastTimePeriod": "10"}),
    "land_use_farms": ("ef_lus_main", {"geo": ["FI"] + list(FINLAND_NUTS2), "lastTimePeriod": "3"}),
}


def preset(name: str, client: "EurostatClient | None" = None) -> SourceResult:
    if name not in PRESETS:
        return SourceResult(error={"source": SOURCE, "message": f"eurostat: unknown preset {name}; "
                                   f"known: {', '.join(PRESETS)}", "status": None, "retryable": False})
    dataset, filters = PRESETS[name]
    return (client or EurostatClient()).query(dataset, filters)


def yield_baseline(rows: list[dict[str, Any]], crop: str, region: str) -> dict[str, Any] | None:
    """Mean, min and max yield (t/ha) over the years present, for a crop in a region."""
    ys = [(r["dims"]["time"], r["value"]) for r in rows
          if r["dims"].get("crops") == crop and r["dims"].get("geo") == region
          and r["dims"].get("strucpro") == "YI_HU_EU" and r["value"] is not None]
    if not ys:
        return None
    vals = [v for _, v in ys]
    return {"crop": crop, "region": region, "years": sorted(t for t, _ in ys), "meanTHa": round(sum(vals) / len(vals), 2),
            "minTHa": min(vals), "maxTHa": max(vals), "n": len(vals)}


# ---- data hub ----------------------------------------------------------------------------
HUB_TABLES = {  # variable id -> (preset, label, unit)
    "stats.organic_area": ("organic_area", "Organic crop area, Finland", "ha"),
    "stats.fertiliser_use": ("fertiliser_use", "Mineral fertiliser use, Finland", "t"),
    "stats.crop_prices": ("crop_prices", "Crop output prices, Finland", "EUR/100 kg"),
    "stats.farm_land_use": ("land_use_farms", "Farm land use by region", "ha"),
}


def hub_capabilities():
    """Extra Eurostat tables (crop yields are wrapped by the hub itself)."""
    from data_sources.hub import Capability, Payload, RateSpec, Tier, Variable, register_variable

    caps = []
    for var, (name, label, unit) in HUB_TABLES.items():
        register_variable(Variable(var, label, "table", unit, ttl_s=7 * 86400, point=False,
                                   description=f"Eurostat {PRESETS[name][0]}"))

        def fetch(q, _name=name):
            res = preset(_name)
            if not res.ok:
                raise ProviderError(SOURCE, res.error.get("message", "failed"))
            return Payload(res.data, [p.model_dump() for p in res.provenance],
                           [{"code": "eu", "message": w} for w in res.warnings])

        caps.append(Capability(provider=f"eurostat_{name}", variable=var, tier=Tier.EUROPEAN, kind="statistic",
                               fetch=fetch, label=f"Eurostat {PRESETS[name][0]}", institute="Eurostat", quality=0.9,
                               rate=RateSpec(10, 1.0), licence="Eurostat reuse policy (CC BY 4.0)", docs=BASE))
    return caps
