"""Growing-season indicators used across Finland: effective temperature sum and frost risk."""
from __future__ import annotations

from datetime import date
from typing import Iterable

from .domain import DayWeather

BASE_C = 5.0  # Finnish convention for the effective temperature sum (tehoisa lämpösumma)


def effective_temperature_sum(days: Iterable[DayWeather], base_c: float = BASE_C) -> float:
    """Sum of (daily mean - 5 C) over days warmer than 5 C. Days without temperatures are skipped."""
    total = 0.0
    for d in days:
        if d.tmin_c is None or d.tmax_c is None:
            continue
        total += max(0.0, (d.tmin_c + d.tmax_c) / 2 - base_c)
    return total


def thermal_growing_season_start(days: list[DayWeather], base_c: float = BASE_C, run: int = 5) -> date | None:
    """First day of the first run of `run` days with a mean above 5 C (FMI's practical definition)."""
    streak = 0
    for i, d in enumerate(days):
        warm = d.tmin_c is not None and d.tmax_c is not None and (d.tmin_c + d.tmax_c) / 2 > base_c
        streak = streak + 1 if warm else 0
        if streak == run:
            return days[i - run + 1].date
    return None


def frost_nights(forecast: Iterable[DayWeather], damage_c: float) -> list[dict]:
    """Forecast nights with frost risk.

    Screen temperature is measured at 2 m. On clear, calm nights the crop canopy can be 2 to 4 C colder,
    so a minimum of +3 C is already 'possible'. ASSUMPTION: thresholds follow common Nordic advice.
    """
    rows = []
    for d in forecast:
        if d.tmin_c is None:
            continue
        if d.tmin_c <= damage_c:
            level = "damaging"
        elif d.tmin_c <= 0:
            level = "likely"
        elif d.tmin_c <= 3:
            level = "possible"
        else:
            continue
        rows.append({"date": d.date.isoformat(), "tMinC": round(d.tmin_c, 1), "level": level})
    return rows
