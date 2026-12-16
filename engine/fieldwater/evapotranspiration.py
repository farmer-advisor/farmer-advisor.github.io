"""FAO-56 reference ET (equation 6, daily) and single crop coefficients."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date


def wind_at_2m(speed_ms: float, height_m: float) -> float:
    """FAO-56 eq. 47."""
    return speed_ms * 4.87 / math.log(67.8 * height_m - 5.42)


def _svp(t: float) -> float:
    return 0.6108 * math.exp(17.27 * t / (t + 237.3))


def extraterrestrial_radiation(lat_deg: float, day_of_year: int) -> float:
    """FAO-56 eq. 21, MJ/m2/day."""
    phi = math.radians(lat_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi * day_of_year / 365)
    dec = 0.409 * math.sin(2 * math.pi * day_of_year / 365 - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(dec))))
    return 24 * 60 / math.pi * 0.0820 * dr * (
        ws * math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.sin(ws)
    )


def reference_et(*, tmax: float, tmin: float, rhmax: float, rhmin: float, u2: float,
                 rs: float, lat: float, elevation_m: float, day: date) -> float:
    """Daily grass reference ET in mm. rs in MJ/m2/day, u2 in m/s at 2 m."""
    if tmax < tmin:
        raise ValueError(f"tmax {tmax} is below tmin {tmin} on {day}")
    t = (tmax + tmin) / 2
    pressure = 101.3 * ((293 - 0.0065 * elevation_m) / 293) ** 5.26
    gamma = 0.000665 * pressure
    delta = 4098 * _svp(t) / (t + 237.3) ** 2
    es = (_svp(tmax) + _svp(tmin)) / 2
    ea = (_svp(tmin) * rhmax / 100 + _svp(tmax) * rhmin / 100) / 2
    ra = extraterrestrial_radiation(lat, day.timetuple().tm_yday)
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rns = 0.77 * rs
    cloud = 1.35 * min(rs / rso, 1.0) - 0.35 if rso > 0 else 0.05
    rnl = 4.903e-9 * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2
    rnl *= (0.34 - 0.14 * math.sqrt(ea)) * max(cloud, 0.05)
    rn = rns - rnl
    top = 0.408 * delta * rn + gamma * 900 / (t + 273) * u2 * (es - ea)
    return max(0.0, top / (delta + gamma * (1 + 0.34 * u2)))


@dataclass(frozen=True)
class Crop:
    kc_ini: float
    kc_mid: float
    kc_end: float
    height_m: float
    stages: tuple[int, int, int, int]  # initial, development, mid, late (days)
    p: float                           # depletion fraction for no stress


# FAO-56 tables 11, 12 and 22. Check against your region before operational use.
CROPS = {
    "snap_bean": Crop(0.50, 1.05, 0.90, 0.4, (20, 30, 30, 10), 0.45),
    "bell_pepper": Crop(0.60, 1.05, 0.90, 0.7, (25, 35, 40, 20), 0.30),
}

# ASSUMPTION: FAO-56 chapter 10 describes a 10 to 30% Kc reduction under plastic mulch.
MULCH_FACTOR = 0.80


def crop_coefficient(crop: Crop, day_of_season: int, season_days: int | None = None,
                     u2: float = 2.0, rhmin: float = 45.0, mulch: bool = False) -> float:
    """Single Kc, with stage lengths scaled to the season and FAO-56 eq. 62 climate adjustment."""
    scale = (season_days or sum(crop.stages)) / sum(crop.stages)
    ini, dev, mid, late = (s * scale for s in crop.stages)
    adjust = (0.04 * (u2 - 2) - 0.004 * (rhmin - 45)) * (crop.height_m / 3) ** 0.3
    k_mid, k_end = crop.kc_mid + adjust, crop.kc_end + adjust
    d = max(0, day_of_season)
    if d <= ini:
        kc = crop.kc_ini
    elif d <= ini + dev:
        kc = crop.kc_ini + (k_mid - crop.kc_ini) * (d - ini) / dev
    elif d <= ini + dev + mid:
        kc = k_mid
    else:
        kc = k_mid + (k_end - k_mid) * min(1.0, (d - ini - dev - mid) / late)
    return kc * (MULCH_FACTOR if mulch else 1.0)
