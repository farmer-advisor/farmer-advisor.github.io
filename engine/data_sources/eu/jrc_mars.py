"""JRC MARS / AGRI4CAST gridded agro-meteorological data (25 km grid, daily, from 1979).

There is no public API: register on https://agri4cast.jrc.ec.europa.eu/DataPortal/, request the
grid weather extract for Finland, and point `Agri4CastGrid.from_csv` at the file. Think of it as
the EU's own agro-weather ledger: coarser than ERA5-Land, but it is what the MARS crop-yield
forecasts are run on, so it is the right baseline when comparing a farm to the EU's outlook.

Files are semicolon separated. Header names differ slightly between extracts, so they are matched
by alias. Units as documented by AGRI4CAST: temperatures C, precipitation mm, radiation kJ/m2/day,
wind m/s at 10 m, vapour pressure hPa, ET0/E0/ES0 mm/day.
"""
from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from ._http import ProviderError, log
from .models import DailyMet, Provenance, SourceResult

SOURCE = "jrc_mars"
PORTAL = "https://agri4cast.jrc.ec.europa.eu/DataPortal/"
BULLETINS = "https://joint-research-centre.ec.europa.eu/monitoring-agricultural-resources-mars/jrc-mars-bulletin_en"

COLS = {
    "grid": ("GRID_NO", "IDGRID", "GRID_ID"),
    "lat": ("LATITUDE", "LAT"),
    "lon": ("LONGITUDE", "LON"),
    "alt": ("ALTITUDE", "ELEVATION"),
    "day": ("DAY", "DATE"),
    "tmax": ("TEMPERATURE_MAX", "TMAX"),
    "tmin": ("TEMPERATURE_MIN", "TMIN"),
    "tavg": ("TEMPERATURE_AVG", "TAVG", "TEMPERATURE_MEAN"),
    "wind": ("WINDSPEED", "WIND_SPEED"),
    "vp": ("VAPOURPRESSURE", "VAPOUR_PRESSURE", "VAPOR_PRESSURE"),
    "rain": ("PRECIPITATION", "PREC", "RAIN"),
    "et0": ("ET0",),
    "rad": ("RADIATION", "GLOBAL_RADIATION"),
    "snow": ("SNOWDEPTH", "SNOW_DEPTH"),
}


def _pick(header: list[str], key: str) -> Optional[str]:
    up = {h.strip().upper(): h for h in header}
    return next((up[a] for a in COLS[key] if a in up), None)


def _f(v: Optional[str]) -> Optional[float]:
    if v is None:
        return None
    v = v.strip()
    if v in ("", "NA", "NaN", "-999", "-9999"):
        return None
    return float(v.replace(",", "."))


def _day(v: str) -> date:
    v = v.strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    raise ProviderError(SOURCE, f"jrc_mars: unrecognised date {v!r}")


@dataclass
class GridCell:
    grid_no: str
    lat: float
    lon: float
    altitude_m: Optional[float]
    days: list[DailyMet]


class Agri4CastGrid:
    def __init__(self, cells: dict[str, GridCell], path: str = "in-memory"):
        self.cells, self.path = cells, path

    @classmethod
    def from_csv(cls, path_or_text: str, *, is_text: bool = False) -> "Agri4CastGrid":
        try:
            text = path_or_text if is_text else open(path_or_text, encoding="utf-8-sig").read()
        except OSError as e:
            raise ProviderError(SOURCE, f"jrc_mars: cannot read {path_or_text}: {e}") from e
        sample = text[:2000]
        delim = ";" if sample.count(";") >= sample.count(",") else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        header = reader.fieldnames or []
        c = {k: _pick(header, k) for k in COLS}
        for need in ("grid", "day", "rain"):
            if not c[need]:
                raise ProviderError(SOURCE, f"jrc_mars: column for {need} not found; header was {header}")
        cells: dict[str, GridCell] = {}
        bad = 0
        for i, r in enumerate(reader, start=2):
            try:
                g = r[c["grid"]].strip()
                cell = cells.get(g)
                if cell is None:
                    cell = cells[g] = GridCell(g, _f(r.get(c["lat"])) or math.nan, _f(r.get(c["lon"])) or math.nan,
                                               _f(r.get(c["alt"])) if c["alt"] else None, [])
                rad = _f(r.get(c["rad"])) if c["rad"] else None
                vp = _f(r.get(c["vp"])) if c["vp"] else None
                cell.days.append(DailyMet(
                    date=_day(r[c["day"]]),
                    tmax_c=_f(r.get(c["tmax"])) if c["tmax"] else None,
                    tmin_c=_f(r.get(c["tmin"])) if c["tmin"] else None,
                    tmean_c=_f(r.get(c["tavg"])) if c["tavg"] else None,
                    rain_mm=_f(r.get(c["rain"])),
                    rs_mj_m2=None if rad is None else rad / 1000,      # kJ -> MJ
                    wind10_ms=_f(r.get(c["wind"])) if c["wind"] else None,
                    vapour_pressure_kpa=None if vp is None else vp / 10,  # hPa -> kPa
                    et0_mm=_f(r.get(c["et0"])) if c["et0"] else None,
                    snow_depth_cm=_f(r.get(c["snow"])) if c["snow"] else None,
                    et0_method="provider" if c["et0"] else None))
            except (ValueError, KeyError) as e:
                bad += 1
                log.debug("jrc_mars: row %d skipped: %s", i, e)
                if bad > 100:
                    raise ProviderError(SOURCE, f"jrc_mars: more than 100 bad rows, last at line {i}: {e}") from e
        for cell in cells.values():
            cell.days.sort(key=lambda d: d.date)
        log.debug("jrc_mars: %d cells, %d bad rows", len(cells), bad)
        return cls(cells, "in-memory" if is_text else path_or_text)

    def nearest(self, lat: float, lon: float) -> tuple[GridCell, float]:
        if not self.cells:
            raise ProviderError(SOURCE, "jrc_mars: grid file has no cells")
        def km(cell: GridCell) -> float:
            p = math.pi / 180
            h = (math.sin((cell.lat - lat) * p / 2) ** 2
                 + math.cos(lat * p) * math.cos(cell.lat * p) * math.sin((cell.lon - lon) * p / 2) ** 2)
            return 12742 * math.asin(math.sqrt(h))
        best = min((c for c in self.cells.values() if not math.isnan(c.lat)), key=km, default=None)
        if best is None:
            raise ProviderError(SOURCE, "jrc_mars: file has no coordinates; pass grid_no instead")
        return best, km(best)

    def daily(self, lat: float, lon: float, start: date, end: date) -> SourceResult:
        try:
            cell, dist = self.nearest(lat, lon)
            days = [d for d in cell.days if start <= d.date <= end]
            warnings = []
            if dist > 25:
                warnings.append(f"Nearest AGRI4CAST cell is {dist:.0f} km away; the file may not cover this field.")
            if not days:
                warnings.append("No days in the requested range in this file.")
            return SourceResult(data=[d.model_dump(mode="json") for d in days], warnings=warnings,
                                provenance=[Provenance(
                                    source=SOURCE, dataset=f"AGRI4CAST gridded agro-meteo, cell {cell.grid_no}",
                                    url=PORTAL, license="AGRI4CAST portal terms (registration)",
                                    attribution="Source: European Commission, Joint Research Centre, AGRI4CAST",
                                    notes=[f"cell centre {dist:.1f} km from the field", "kJ/m2 -> MJ/m2; hPa -> kPa",
                                           f"file {self.path}"])])
        except ProviderError as e:
            return SourceResult(error=e.to_error())
