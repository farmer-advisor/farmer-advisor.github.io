"""European soil: SoilGrids 2.0 (ISRIC) by depth, LUCAS topsoil points (ESDAC), and a pedotransfer
step that turns texture into the water numbers the engine needs.

Analogy: texture (sand, silt, clay) is the shape of a sponge's holes; field capacity and wilting
point say how full the sponge is when it stops dripping and when the plant can no longer squeeze
it. Saxton and Rawls (2006) is the recipe that converts one into the other.

For Finland, prefer national soil data (GTK, Luke) where it exists; these are fallbacks and
cross-checks. Organic soils (peat, histosols) are outside the pedotransfer's range.
"""
from __future__ import annotations

import csv
import io
import math
from datetime import datetime
from typing import Any

from fieldwater.domain import SoilProfile

from ._http import HttpClient, ProviderError, log
from .models import Provenance, SoilHorizonEU, SourceResult

SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
SG_PROPERTIES = ["sand", "silt", "clay", "soc", "bdod", "phh2o", "wv0033", "wv1500"]
SG_DEPTHS = ["0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm"]


# ==== pedotransfer =============================================================================
def saxton_rawls(sand_pct: float, clay_pct: float, om_pct: float) -> tuple[float, float]:
    """Saxton and Rawls (2006) eqs. 1-2: (field capacity, wilting point) in % volume.

    Valid for mineral soils with OM <= 8 % and clay <= 60 %; outside that the caller is warned.
    """
    s, c, om = sand_pct / 100, clay_pct / 100, min(om_pct, 8.0)
    t1500 = -0.024 * s + 0.487 * c + 0.006 * om + 0.005 * s * om - 0.013 * c * om + 0.068 * s * c + 0.031
    wp = t1500 + (0.14 * t1500 - 0.02)
    t33 = -0.251 * s + 0.195 * c + 0.011 * om + 0.006 * s * om - 0.027 * c * om + 0.452 * s * c + 0.299
    fc = t33 + (1.283 * t33 ** 2 - 0.374 * t33 - 0.015)
    return round(fc * 100, 2), round(wp * 100, 2)


def profile_to_engine(horizons: list[SoilHorizonEU], root_depth_cm: float = 40.0) -> tuple[SoilProfile, list[str]]:
    """Depth-weighted AWC over the root zone -> engine SoilProfile.

    ASSUMPTION: 40 cm default rooting for spring cereals and grass early in the Finnish season.
    """
    notes, mm, covered = [], 0.0, 0.0
    fc_weighted = 0.0
    for h in sorted(horizons, key=lambda h: h.top_cm):
        top, bottom = h.top_cm, min(h.bottom_cm, root_depth_cm)
        if bottom <= top:
            continue
        fc, wp = h.field_capacity_pct_vol, h.wilting_point_pct_vol
        if (fc is None or wp is None) and None not in (h.sand_pct, h.clay_pct):
            om = (h.organic_carbon_g_kg or 0) / 10 * 1.724  # g/kg C -> % OM (van Bemmelen)
            if om > 8 or (h.clay_pct or 0) > 60:
                notes.append(f"{top:g}-{bottom:g} cm: OM {om:.1f} % or clay {h.clay_pct} % outside Saxton-Rawls range")
            fc, wp = saxton_rawls(h.sand_pct, h.clay_pct, om)
            notes.append(f"{top:g}-{bottom:g} cm: FC/WP from texture (Saxton-Rawls 2006)")
        if fc is None or wp is None:
            notes.append(f"{top:g}-{bottom:g} cm: no water data, layer skipped")
            continue
        thick = bottom - top
        mm += max(0.0, fc - wp) / 100 * thick * 10
        fc_weighted += fc * thick
        covered += thick
    if covered == 0:
        raise ProviderError("soil_eu", "soil_eu: no horizon with water data in the root zone")
    return (SoilProfile(awc_mm_per_mm=round(mm / (covered * 10), 4), root_depth_mm=covered * 10,
                        field_capacity_pct=round(fc_weighted / covered, 1)), notes)


# ==== SoilGrids =================================================================================
def parse_soilgrids(payload: dict) -> list[SoilHorizonEU]:
    """SoilGrids v2 JSON -> horizons. Values are stored as integers; divide by unit_measure.d_factor."""
    layers = payload.get("properties", {}).get("layers", [])
    if not layers:
        raise ProviderError("soilgrids", "soilgrids: response had no layers (point may be water or outside coverage)")
    by_depth: dict[str, dict[str, Any]] = {}
    for layer in layers:
        name, factor = layer["name"], float(layer.get("unit_measure", {}).get("d_factor", 1)) or 1
        for d in layer.get("depths", []):
            v = d.get("values", {}).get("mean")
            rng = d.get("range", {})
            slot = by_depth.setdefault(d["label"], {"top": rng.get("top_depth"), "bottom": rng.get("bottom_depth")})
            slot[name] = None if v is None else v / factor
    out = []
    for label, v in by_depth.items():
        if v["top"] is None:
            top, bottom = (float(x) for x in label.replace("cm", "").split("-"))
        else:
            top, bottom = float(v["top"]), float(v["bottom"])
        out.append(SoilHorizonEU(
            top_cm=top, bottom_cm=bottom, sand_pct=v.get("sand"), silt_pct=v.get("silt"), clay_pct=v.get("clay"),
            organic_carbon_g_kg=v.get("soc"), ph_h2o=v.get("phh2o"), bulk_density_g_cm3=v.get("bdod"),
            # wv0033/wv1500 arrive in 10^-3 cm3/cm3 after d_factor 10 -> divide by 10 more for % vol.
            field_capacity_pct_vol=None if v.get("wv0033") is None else v["wv0033"] / 10,
            wilting_point_pct_vol=None if v.get("wv1500") is None else v["wv1500"] / 10))
    return sorted(out, key=lambda h: h.top_cm)


class SoilGridsClient:
    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient("soilgrids", timeout=60, retries=2, backoff=13)  # 5 req/min fair use

    def profile(self, lat: float, lon: float, root_depth_cm: float = 40.0) -> SourceResult:
        params = [("lon", round(lon, 5)), ("lat", round(lat, 5)), ("value", "mean")]
        params += [("property", p) for p in SG_PROPERTIES] + [("depth", d) for d in SG_DEPTHS]
        try:
            horizons = parse_soilgrids(self.http.get_json(SOILGRIDS_URL, params=params))
            engine, notes = profile_to_engine(horizons, root_depth_cm)
            return SourceResult(data={"horizons": [h.model_dump() for h in horizons],
                                      "engine": engine.model_dump()},
                                warnings=[n for n in notes if "outside" in n],
                                provenance=[Provenance(source="soilgrids", dataset="SoilGrids 2.0 (250 m)",
                                                       url=SOILGRIDS_URL, license="CC-BY 4.0",
                                                       attribution="SoilGrids 2.0, ISRIC World Soil Information",
                                                       notes=notes + ["Modelled, not measured; prefer GTK/Luke data"])])
        except ProviderError as e:
            if e.status in (502, 503, 404):
                e.message += " (SoilGrids REST was paused on 2026-12-17; use national soil data or the WCS)"
            return SourceResult(error=e.to_error())


# ==== LUCAS topsoil ===========================================================================
class LucasTopsoil:
    """LUCAS 2018 topsoil CSV (from ESDAC, under a personal licence). Never commit the file.

    Coordinates are not in the topsoil CSV in every release; pass the LUCAS grid/points file
    (POINT_ID with TH_LAT/TH_LONG or GPS_LAT/GPS_LONG) as `points_csv` to join them.
    """
    ID = ("POINT_ID", "POINTID")
    LAT = ("TH_LAT", "GPS_LAT", "LAT", "LATITUDE")
    LON = ("TH_LONG", "GPS_LONG", "LON", "LONG", "LONGITUDE")
    VALUES = {"ph_h2o": ("PH_H2O", "PH_IN_H2O"), "ph_cacl2": ("PH_CACL2", "PH_IN_CACL2"),
              "oc_g_kg": ("OC",), "n_g_kg": ("N",), "p_mg_kg": ("P",), "k_mg_kg": ("K",),
              "caco3_g_kg": ("CACO3",), "ec_ms_m": ("EC",), "clay_pct": ("CLAY",), "silt_pct": ("SILT",),
              "sand_pct": ("SAND",)}

    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows

    @staticmethod
    def _read(text: str) -> tuple[list[dict[str, str]], dict[str, str]]:
        delim = ";" if text[:2000].count(";") > text[:2000].count(",") else ","
        r = csv.DictReader(io.StringIO(text), delimiter=delim)
        return list(r), {h.strip().upper(): h for h in (r.fieldnames or [])}

    @classmethod
    def from_csv(cls, topsoil_text: str, points_text: str | None = None) -> "LucasTopsoil":
        rows, cols = cls._read(topsoil_text)
        idc = next((cols[c] for c in cls.ID if c in cols), None)
        if not idc:
            raise ProviderError("lucas_soil", f"lucas_soil: no POINT_ID column in {list(cols)}")
        coords: dict[str, tuple[float, float]] = {}
        for text in filter(None, [topsoil_text, points_text]):
            prow, pcols = cls._read(text)
            pid = next((pcols[c] for c in cls.ID if c in pcols), None)
            la = next((pcols[c] for c in cls.LAT if c in pcols), None)
            lo = next((pcols[c] for c in cls.LON if c in pcols), None)
            if pid and la and lo:
                for p in prow:
                    try:
                        coords[p[pid].strip()] = (float(p[la]), float(p[lo]))
                    except (ValueError, TypeError):
                        continue
        out = []
        for r in rows:
            pid = r[idc].strip()
            if pid not in coords:
                continue
            rec: dict[str, Any] = {"point_id": pid, "lat": coords[pid][0], "lon": coords[pid][1]}
            for key, names in cls.VALUES.items():
                col = next((cols[n] for n in names if n in cols), None)
                raw = (r.get(col) or "").strip() if col else ""
                try:
                    rec[key] = float(raw.replace(",", ".")) if raw and raw[0] not in "<>" else None
                except ValueError:
                    rec[key] = None  # "< LOD" and similar
            out.append(rec)
        if not out:
            raise ProviderError("lucas_soil", "lucas_soil: no rows with coordinates; pass the LUCAS points file too")
        log.debug("lucas_soil: %d points with coordinates", len(out))
        return cls(out)

    def nearest(self, lat: float, lon: float, k: int = 3, max_km: float = 30) -> SourceResult:
        def km(r):
            p = math.pi / 180
            h = (math.sin((r["lat"] - lat) * p / 2) ** 2
                 + math.cos(lat * p) * math.cos(r["lat"] * p) * math.sin((r["lon"] - lon) * p / 2) ** 2)
            return 12742 * math.asin(math.sqrt(h))
        ranked = sorted(({**r, "distanceKm": round(km(r), 2)} for r in self.rows), key=lambda r: r["distanceKm"])
        near = [r for r in ranked[:k] if r["distanceKm"] <= max_km]
        warnings = [] if near else [f"No LUCAS point within {max_km} km; nearest is {ranked[0]['distanceKm']} km away"]
        return SourceResult(data=near, warnings=warnings, provenance=[Provenance(
            source="lucas_soil", dataset="LUCAS 2018 topsoil (0-20 cm)",
            url="https://esdac.jrc.ec.europa.eu/content/lucas-2018-topsoil-data",
            license="ESDAC personal licence: no redistribution; aggregate before publishing",
            attribution=("The LUCAS 2018 topsoil dataset used in this work was made available by the European "
                         "Commission through the European Soil Data Centre managed by the Joint Research Centre (JRC)"),
            notes=["Point samples near, not in, the field", f"read {datetime.now():%Y-%m-%d}"])])
