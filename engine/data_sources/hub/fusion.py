"""Data fusion for daily series: the best source sets the frame, the next ones fill its holes.

Analogy: a patchwork quilt sewn onto a base cloth. The highest-ranked source is the cloth; a lower-ranked
source only patches holes (missing days, or missing fields on a day) and never overwrites a value that is
there. Each patched value is labelled with its source, so provenance is kept per value, not per answer.

Row label written by ``merge_series``:
    row["src"]    = provider that supplied the row itself
    row["filled"] = {field: provider} for values patched in from another source (absent when none)
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

CORE_FIELDS = ("tmax", "tmin", "rain")  # a day missing one of these counts as a gap worth filling


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def find_gaps(rows: list[dict], fields: Iterable[str], start: date | None, end: date | None) -> list[date]:
    """Dates in [start, end] that are missing, or that miss a core field."""
    core = [f for f in CORE_FIELDS if f in tuple(fields)]
    by_date = {r["date"]: r for r in rows}
    if start is None or end is None:
        dates = sorted(by_date)
    else:
        dates = _days(start, end)
    gaps = []
    for d in dates:
        r = by_date.get(d)
        if r is None or any(r.get(f) is None for f in core):
            gaps.append(d)
    return gaps


def label(rows: list[dict], provider: str) -> list[dict]:
    for r in rows:
        r.setdefault("src", provider)
    return rows


def merge_series(base: list[dict], patch: list[dict], provider: str, fields: Iterable[str],
                 start: date | None = None, end: date | None = None) -> tuple[list[dict], int, int]:
    """Fill ``base`` from ``patch`` in place of missing values. Returns (rows, values_filled, days_added)."""
    fields = tuple(fields)
    by_date = {r["date"]: r for r in base}
    filled = added = 0
    for p in patch:
        d = p.get("date")
        if d is None or (start and d < start) or (end and d > end):
            continue
        r = by_date.get(d)
        if r is None:
            new = {k: v for k, v in p.items() if k not in ("src", "filled")}
            new["src"] = provider
            by_date[d] = new
            added += 1
            continue
        for f in fields:
            if r.get(f) is None and p.get(f) is not None:
                r[f] = p[f]
                r.setdefault("filled", {})[f] = provider
                filled += 1
    return [by_date[d] for d in sorted(by_date)], filled, added


def value_sources(row: dict, fields: Iterable[str]) -> dict[str, str]:
    """Per-field provider for one fused row, e.g. {"tmax": "fmi", "rain": "era5land"}."""
    base = row.get("src", "unknown")
    fill = row.get("filled", {})
    return {f: fill.get(f, base) for f in fields if row.get(f) is not None}
