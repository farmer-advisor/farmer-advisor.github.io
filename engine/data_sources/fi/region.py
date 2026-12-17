"""Coverage area: mainland Finland and Aland, as a coarse polygon (about 5 km accuracy at the border).

ASSUMPTION: drawn by hand from the national border. Replace with the official boundary from the
National Land Survey (MML) if points near the border matter.
"""
from __future__ import annotations

TIME_ZONE = "Europe/Helsinki"

# (lon, lat), counter-clockwise from the north-west tip.
FINLAND = [
    (20.55, 69.06), (21.60, 69.27), (22.40, 68.95), (23.00, 68.70), (24.00, 68.75), (24.90, 68.60),
    (25.70, 68.90), (26.00, 69.50), (26.50, 69.94), (27.90, 70.09), (28.40, 69.80), (29.30, 69.50),
    (28.90, 69.05), (28.40, 68.50), (28.70, 68.10), (30.00, 67.70), (29.10, 66.90), (30.10, 65.70),
    (29.70, 64.80), (30.60, 64.20), (30.00, 63.50), (31.50, 62.90), (30.20, 61.80), (29.00, 61.20),
    (27.80, 60.55), (26.00, 60.35), (24.00, 59.95), (22.90, 59.80), (21.40, 60.20), (19.50, 59.90),
    (19.40, 60.40), (21.00, 60.90), (21.30, 61.00), (21.40, 62.30), (21.00, 63.00), (22.30, 63.90),
    (24.50, 64.80), (25.20, 65.30), (24.60, 65.65), (24.15, 65.80), (23.65, 66.40), (23.90, 67.00),
    (23.60, 67.80), (22.40, 68.40), (21.00, 68.90),
]
BBOX = (min(p[1] for p in FINLAND), max(p[1] for p in FINLAND),
        min(p[0] for p in FINLAND), max(p[0] for p in FINLAND))  # south, north, west, east


def covered(lat: float, lon: float) -> bool:
    """Ray casting point-in-polygon."""
    s, n, w, e = BBOX
    if not (s <= lat <= n and w <= lon <= e):
        return False
    inside, j = False, len(FINLAND) - 1
    for i, (xi, yi) in enumerate(FINLAND):
        xj, yj = FINLAND[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def is_coastal(lat: float, lon: float) -> bool:
    """Rough test for FAO-56's coastal radiation coefficient: within about 40 km of the coast."""
    coast = [p for p in FINLAND[25:]]  # south and west coast vertices
    return any(abs(lat - y) < 0.36 and abs(lon - x) < 0.75 for x, y in coast)
