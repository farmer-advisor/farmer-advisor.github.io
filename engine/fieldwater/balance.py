"""Daily root-zone water balance (FAO-56 chapter 8). Works on scalars or numpy arrays."""
from __future__ import annotations

import numpy as np

# SCS curve numbers, row crops in good condition (USDA TR-55).
CURVE_NUMBER = {"A": 67, "B": 78, "C": 85, "D": 89}


def curve_number(group: str) -> float:
    """Dual groups such as C/D use the drained (first) class."""
    return CURVE_NUMBER.get((group or "B")[0].upper(), 78)


def runoff(rain_mm, cn: float):
    s = 25400.0 / cn - 254.0
    excess = np.maximum(np.asarray(rain_mm, dtype=float) - 0.2 * s, 0.0)
    return excess ** 2 / (excess + s)


def stress_coefficient(depletion, taw, raw):
    return np.clip((taw - depletion) / np.maximum(taw - raw, 1e-9), 0.0, 1.0)


def step(depletion, taw, raw, rain, irrigation_net, etc, cn: float) -> dict:
    """Advance one day. Irrigation is applied in the morning, rain and ET follow."""
    after_irrigation = depletion - irrigation_net
    drain_irrigation = np.maximum(-after_irrigation, 0.0)
    morning = np.maximum(after_irrigation, 0.0)
    ks = stress_coefficient(morning, taw, raw)
    ro = runoff(rain, cn)
    crop_et = ks * etc
    end = morning - (rain - ro) + crop_et
    drain_rain = np.maximum(-end, 0.0)
    return {
        "depletion": np.clip(end, 0.0, taw),
        "ks": ks,
        "etc": crop_et,
        "runoff": ro,
        "drainage": drain_irrigation + drain_rain,
    }
