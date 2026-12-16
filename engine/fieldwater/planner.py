"""Multi-day irrigation plan by dynamic programming.

Priority order: avoid stress, use least water, drain least, run fewest events.
The weights below are far enough apart to act as a ranking.
"""
from __future__ import annotations

import numpy as np

from .balance import step

W_STRESS, W_WATER, W_DRAIN, W_EVENT = 1000.0, 1.0, 0.1, 0.05


def allowed_net_depths(taw: float, rate_mm_h: float | None, efficiency: float,
                       max_hours: float | None, min_minutes: float | None, step_mm: float = 1.0) -> np.ndarray:
    """Net depths (mm) one day can deliver, always including zero."""
    upper, lower = taw, step_mm
    if rate_mm_h:
        upper = min(upper, rate_mm_h * (max_hours or 24.0) * efficiency)
        lower = max(lower, rate_mm_h * (min_minutes or 0.0) / 60.0 * efficiency)
    if upper < lower:
        return np.array([0.0])
    depths = np.arange(lower, upper + 1e-9, step_mm)
    return np.unique(np.concatenate([[0.0], depths, [upper]]))


def plan(start_depletion: float, taw: float, raw: float, rain, etc, blocked, depths: np.ndarray,
         cn: float, grid_size: int = 81) -> np.ndarray:
    """Return the net irrigation for each day."""
    n = len(rain)
    if not (len(etc) == len(blocked) == n):
        raise ValueError("rain, etc and blocked must have the same length")
    grid = np.linspace(0.0, taw, grid_size)
    value = np.zeros(grid_size)
    tables = []

    def costs(states, day, future):
        acts = np.array([0.0]) if blocked[day] else depths
        s, a = np.meshgrid(states, acts, indexing="ij")
        r = step(s, taw, raw, rain[day], a, etc[day], cn)
        total = (W_STRESS * np.maximum(r["depletion"] - raw, 0.0) + W_WATER * a
                 + W_DRAIN * r["drainage"] + W_EVENT * (a > 0)
                 + np.interp(r["depletion"], grid, future))
        return acts, total

    for day in reversed(range(n)):
        tables.insert(0, value)
        _, total = costs(grid, day, value)
        value = total.min(axis=1)

    result, depletion = np.zeros(n), float(start_depletion)
    for day in range(n):
        acts, total = costs(np.array([depletion]), day, tables[day])
        result[day] = acts[int(total[0].argmin())]
        depletion = float(step(depletion, taw, raw, rain[day], result[day], etc[day], cn)["depletion"])
    return result
