"""ETRS-TM35FIN (EPSG:3067) <-> WGS84, so GTK and MML responses need no projection library.

Transverse Mercator on GRS80, central meridian 27 E, scale 0.9996, false easting 500 000 m.
Formulas: Krueger series as in the JHS 197 recommendation; accuracy well under 1 m inside Finland.
"""
from __future__ import annotations

import math

A, F = 6378137.0, 1 / 298.257222101
K0, LON0, FE = 0.9996, math.radians(27.0), 500000.0
N_ = F / (2 - F)
A1 = A / (1 + N_) * (1 + N_ ** 2 / 4 + N_ ** 4 / 64)
E2 = F * (2 - F)
E = math.sqrt(E2)
H = [N_ / 2 - 2 * N_ ** 2 / 3 + 5 * N_ ** 3 / 16, 13 * N_ ** 2 / 48 - 3 * N_ ** 3 / 5, 61 * N_ ** 3 / 240]
H_INV = [N_ / 2 - 2 * N_ ** 2 / 3 + 37 * N_ ** 3 / 96, N_ ** 2 / 48 + N_ ** 3 / 15, 17 * N_ ** 3 / 480]


def to_tm35fin(lat: float, lon: float) -> tuple[float, float]:
    """Returns (easting, northing) in metres."""
    phi, lam = math.radians(lat), math.radians(lon) - LON0
    q = math.asinh(math.tan(phi)) - E * math.atanh(E * math.sin(phi))
    beta = math.atan(math.sinh(q))
    eta0 = math.atanh(math.cos(beta) * math.sin(lam))
    xi0 = math.asin(math.sin(beta) * math.cosh(eta0))
    xi, eta = xi0, eta0
    for k, h in enumerate(H, 1):
        xi += h * math.sin(2 * k * xi0) * math.cosh(2 * k * eta0)
        eta += h * math.cos(2 * k * xi0) * math.sinh(2 * k * eta0)
    return FE + A1 * K0 * eta, A1 * K0 * xi


def from_tm35fin(easting: float, northing: float) -> tuple[float, float]:
    """Returns (lat, lon) in degrees."""
    xi, eta = northing / (A1 * K0), (easting - FE) / (A1 * K0)
    xi0, eta0 = xi, eta
    for k, h in enumerate(H_INV, 1):
        xi0 -= h * math.sin(2 * k * xi) * math.cosh(2 * k * eta)
        eta0 -= h * math.cos(2 * k * xi) * math.sinh(2 * k * eta)
    beta = math.asin(math.sin(xi0) / math.cosh(eta0))
    lam = math.asin(math.tanh(eta0) / math.cos(beta))
    q = math.asinh(math.tan(beta))
    phi = math.atan(math.sinh(q))
    for _ in range(6):  # fixed-point iteration for latitude
        phi = math.atan(math.sinh(q + E * math.atanh(E * math.sin(phi))))
    return math.degrees(phi), math.degrees(lam + LON0)
