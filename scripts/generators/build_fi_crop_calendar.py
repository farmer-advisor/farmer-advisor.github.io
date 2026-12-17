"""Draws spec/data/finland-crop-calendar.svg from engine/fieldwater/data/finland (zone I and zone IV).

Run from the repository root:  PYTHONPATH=engine python scripts/generators/build_fi_crop_calendar.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from fieldwater import agronomy_fi as kb

OUT = Path(__file__).parents[2] / "spec/data/finland-crop-calendar.svg"
LEFT, TOP, ROW, WIDTH = 230, 92, 34, 1000
MONTHS = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct"]
START, END = date(2027, 4, 1), date(2027, 10, 31)
SOW, HARVEST, NORTH = "#2f7d4f", "#c98a1b", "#6b8fc7"


def x(d: date) -> float:
    d = d.replace(year=START.year)
    span = (END - START).days
    return LEFT + max(0, min(span, (d - START).days)) / span * (WIDTH - LEFT - 20)


def bar(a: str, b: str, y: float, h: float, color: str, title: str) -> str:
    x0, x1 = x(date.fromisoformat(a)), x(date.fromisoformat(b))
    return (f'<rect x="{x0:.1f}" y="{y:.1f}" width="{max(x1 - x0, 2):.1f}" height="{h}" rx="3" fill="{color}">'
            f'<title>{escape(title)}</title></rect>')


def main() -> int:
    try:
        crops = list(kb.load().crops.values())
    except kb.KnowledgeError as exc:
        print(f"Knowledge base error: {exc}", file=sys.stderr)
        return 1
    height = TOP + ROW * len(crops) + 60
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" font-family="Inter, Arial, sans-serif">',
             f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
             '<text x="20" y="28" font-size="18" font-weight="600" fill="#1d2b24">Finnish field crop calendar: zone I (south) and zone IV (north)</text>',
             '<text x="20" y="48" font-size="12" fill="#55615a">Estimates from engine/fieldwater/data/finland/crops.json. Thin bars: zone IV. Winter cereals: autumn sowing, harvest the next summer.</text>']
    for i, m in enumerate(MONTHS):
        mx = x(date(2027, 4 + i, 1))
        parts.append(f'<line x1="{mx:.1f}" y1="{TOP - 8}" x2="{mx:.1f}" y2="{TOP + ROW * len(crops)}" stroke="#e3e7e4"/>')
        parts.append(f'<text x="{mx + 4:.1f}" y="{TOP - 12}" font-size="12" fill="#55615a">{m}</text>')
    for r, crop in enumerate(crops):
        y = TOP + r * ROW
        parts.append(f'<text x="20" y="{y + 15}" font-size="13" fill="#1d2b24">{escape(crop.names["en"].split(" (")[0])}</text>')
        parts.append(f'<text x="20" y="{y + 28}" font-size="10" fill="#7a857f">{escape(crop.names["fi"])} · zones {"-".join([crop.zones[0], crop.zones[-1]])}</text>')
        south = kb.crop_calendar(crop.id, "I", 2027)
        parts.append(bar(*south["sow"], y + 4, 12, SOW, f"{crop.names['en']} zone I sowing"))
        cuts = crop.calendar_zone_I.model_dump().get("cuts")
        for a, b in ([[f"2027-{w['window'][0]}", f"2027-{w['window'][1]}"] for w in cuts] if cuts else [south["harvest"]]):
            parts.append(bar(a, b, y + 4, 12, HARVEST, f"{crop.names['en']} zone I harvest"))
        if "IV" in crop.zones:
            north = kb.crop_calendar(crop.id, "IV", 2027)
            parts.append(bar(*north["sow"], y + 19, 5, NORTH, f"{crop.names['en']} zone IV sowing"))
            parts.append(bar(*north["harvest"], y + 19, 5, NORTH, f"{crop.names['en']} zone IV harvest"))
    ly = TOP + ROW * len(crops) + 25
    for i, (label, color) in enumerate([("Sowing, zone I", SOW), ("Harvest or silage cut, zone I", HARVEST), ("Zone IV (shifted later)", NORTH)]):
        lx = LEFT + i * 200
        parts.append(f'<rect x="{lx}" y="{ly - 10}" width="14" height="10" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{lx + 20}" y="{ly}" font-size="12" fill="#1d2b24">{label}</text>')
    parts.append("</svg>")
    OUT.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
