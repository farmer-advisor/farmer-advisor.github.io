"""Monte Carlo futures. One Draws object is reused across scenarios (common random numbers)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .balance import step

# ASSUMPTION: spreads are placeholders until forecast checking gives real error statistics.
SPREAD = {"rain": 0.5, "et": 0.12, "soil": 0.12, "start": 0.15, "efficiency": 0.06, "kc": 0.08}


@dataclass(frozen=True)
class Draws:
    occurs: np.ndarray       # (members, days) uniform, decides whether rain falls
    rain: np.ndarray         # (members, days) multiplier with mean 1
    et: np.ndarray
    soil: np.ndarray         # (members, 1)
    start: np.ndarray
    efficiency: np.ndarray
    kc: np.ndarray


def draw(members: int, days: int, seed: int) -> Draws:
    rng = np.random.default_rng(seed)
    shape = 1 / SPREAD["rain"] ** 2

    def factor(name, size):
        return np.clip(rng.normal(1.0, SPREAD[name], size), 0.5, 1.5)

    return Draws(rng.random((members, days)), rng.gamma(shape, 1 / shape, (members, days)),
                 factor("et", (members, days)), factor("soil", (members, 1)), factor("start", (members, 1)),
                 factor("efficiency", (members, 1)), factor("kc", (members, 1)))


def rain_members(draws: Draws, rain, pop_pct) -> np.ndarray:
    """Wet days keep the expected rain, so the mean over members matches the forecast."""
    pop = np.clip(np.asarray(pop_pct, float) / 100, 0.0, 1.0)
    rain = np.asarray(rain, float)
    pop = np.where((rain > 0) & (pop < 0.05), 0.05, pop)
    wet_amount = np.divide(rain, pop, out=np.zeros_like(rain), where=pop > 0)
    return (draws.occurs < pop) * wet_amount * draws.rain


def run(draws: Draws, *, start: float, taw: float, raw: float, rain: np.ndarray, etc, irrigation_net,
        cn: float) -> dict:
    members, days = draws.occurs.shape
    taw_m = taw * draws.soil[:, 0]
    raw_m = raw * draws.soil[:, 0]
    dep = np.clip(start * draws.start[:, 0], 0, taw_m)
    out = {k: np.zeros((members, days)) for k in ("depletion", "ks", "drainage")}
    for d in range(days):
        net = irrigation_net[d] * draws.efficiency[:, 0]
        r = step(dep, taw_m, raw_m, rain[:, d], net, etc[d] * draws.et[:, d] * draws.kc[:, 0], cn)
        dep = r["depletion"]
        for k in out:
            out[k][:, d] = r[k]
    out["stressed"] = out["depletion"] > raw_m[:, None] + 1e-9
    return out


def drivers(draws: Draws, rain: np.ndarray, final_depletion: np.ndarray) -> list[dict]:
    """Share of influence of each uncertain input, from squared correlations."""
    inputs = {"Forecast rain": rain.sum(axis=1), "Forecast ET": draws.et.mean(axis=1),
              "Soil water capacity": draws.soil[:, 0], "Starting soil water": draws.start[:, 0],
              "Irrigation efficiency": draws.efficiency[:, 0], "Crop coefficient": draws.kc[:, 0]}
    score = {}
    for name, x in inputs.items():
        flat = x.std() < 1e-12 or final_depletion.std() < 1e-12
        score[name] = 0.0 if flat else float(np.corrcoef(x, final_depletion)[0, 1] ** 2)
    total = sum(score.values()) or 1.0
    return sorted(({"input": k, "share": round(v / total, 3)} for k, v in score.items()),
                  key=lambda r: -r["share"])
