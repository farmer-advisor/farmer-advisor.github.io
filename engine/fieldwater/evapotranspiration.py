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


def solar_from_temperature(tmax: float, tmin: float, lat: float, day: date, krs: float = 0.16) -> float:
    """FAO-56 eq. 50 (Hargreaves radiation), MJ/m2/day. krs 0.16 inland, 0.19 on the coast.

    Used when a station does not measure global radiation, which is true for most FMI stations.
    """
    ra = extraterrestrial_radiation(lat, day.timetuple().tm_yday)
    return krs * math.sqrt(max(0.0, tmax - tmin)) * ra


def reference_et_from_temperature(*, tmax: float, tmin: float, lat: float, elevation_m: float, day: date,
                                  u2: float | None = None, rh_mean: float | None = None,
                                  rs: float | None = None, coastal: bool = False) -> float:
    """Penman-Monteith with FAO-56's procedure for missing data (chapter 3).

    Missing humidity: dew point is taken as Tmin (eq. 48). Missing wind: 2 m/s. Missing radiation: eq. 50.
    Any measured value that is given replaces its estimate.
    """
    if tmax < tmin:
        raise ValueError(f"tmax {tmax} is below tmin {tmin} on {day}")
    if rs is None:
        rs = solar_from_temperature(tmax, tmin, lat, day, 0.19 if coastal else 0.16)
    if rh_mean is not None:
        ea = rh_mean / 100 * (_svp(tmax) + _svp(tmin)) / 2
    else:
        ea = _svp(tmin)
    # reference_et takes RH limits; choose them so that its ea equals the ea above.
    rhmax = min(100.0, 100 * ea / _svp(tmin))
    rhmin = min(100.0, max(0.0, 100 * (2 * ea - _svp(tmin) * rhmax / 100) / _svp(tmax)))
    return reference_et(tmax=tmax, tmin=tmin, rhmax=rhmax, rhmin=rhmin, u2=2.0 if u2 is None else u2,
                        rs=rs, lat=lat, elevation_m=elevation_m, day=day)


@dataclass(frozen=True)
class Crop:
    kc_ini: float
    kc_mid: float
    kc_end: float
    height_m: float
    stages: tuple[int, int, int, int]  # initial, development, mid, late (days)
    p: float                           # depletion fraction for no stress
    root_depth_mm: float = 600         # effective root depth for scheduling
    frost_damage_c: float = -1.0       # air temperature at which leaves or flowers are damaged


# Kc, height and p: FAO-56 tables 12 and 22. Stage lengths: FAO-56 table 11, shortened towards a
# Finnish season (about 90 to 120 frost-free days); they are scaled again to the grower's own
# planting and end dates. Root depths: low end of FAO-56 table 22, because Finnish fields are often
# shallow-rooted on clay and cold subsoil.
# Frost damage temperatures: ASSUMPTION from general agronomy texts. Check with ProAgria or Luke
# before using them for alerts.
CROPS = {
    "potato":        Crop(0.50, 1.15, 0.75, 0.6, (25, 30, 45, 20), 0.35, 400, -1.0),
    "strawberry":    Crop(0.40, 0.85, 0.75, 0.2, (20, 30, 50, 20), 0.20, 200, -1.0),
    "carrot":        Crop(0.70, 1.05, 0.95, 0.3, (20, 30, 50, 20), 0.35, 400, -3.0),
    "onion":         Crop(0.70, 1.05, 0.75, 0.4, (15, 25, 50, 25), 0.30, 300, -3.0),
    "cabbage":       Crop(0.70, 1.05, 0.95, 0.4, (25, 35, 40, 15), 0.45, 400, -4.0),
    "spring_barley": Crop(0.30, 1.15, 0.25, 0.8, (15, 25, 40, 20), 0.55, 600, -3.0),
    "spring_wheat":  Crop(0.30, 1.15, 0.40, 0.9, (15, 25, 45, 20), 0.55, 600, -3.0),
    "oats":          Crop(0.30, 1.15, 0.25, 1.0, (15, 25, 45, 20), 0.55, 600, -3.0),
}
CROP_LABELS = {"potato": "Potato", "strawberry": "Strawberry", "carrot": "Carrot", "onion": "Onion",
               "cabbage": "Cabbage", "spring_barley": "Spring barley", "spring_wheat": "Spring wheat",
               "oats": "Oats"}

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
