"""Offline gazetteer: municipalities with much farmland, plus research stations.

Coordinates are town centres rounded to 0.01 degree. Used when no MML API key is set, and in tests.
"""
from __future__ import annotations

PLACES: list[tuple[str, str, float, float]] = [
    # (name, region, lat, lon)
    ("Jokioinen", "Kanta-Häme", 60.81, 23.49), ("Mustiala", "Kanta-Häme", 60.82, 23.75),
    ("Hämeenlinna", "Kanta-Häme", 61.00, 24.46), ("Forssa", "Kanta-Häme", 60.81, 23.62),
    ("Loimaa", "Varsinais-Suomi", 60.85, 23.06), ("Salo", "Varsinais-Suomi", 60.38, 23.13),
    ("Turku", "Varsinais-Suomi", 60.45, 22.27), ("Mynämäki", "Varsinais-Suomi", 60.68, 21.99),
    ("Pori", "Satakunta", 61.48, 21.80), ("Huittinen", "Satakunta", 61.18, 22.70),
    ("Tampere", "Pirkanmaa", 61.50, 23.76), ("Lahti", "Päijät-Häme", 60.98, 25.66),
    ("Kouvola", "Kymenlaakso", 60.87, 26.70), ("Porvoo", "Uusimaa", 60.39, 25.66),
    ("Helsinki", "Uusimaa", 60.17, 24.94), ("Mikkeli", "Etelä-Savo", 61.69, 27.27),
    ("Kuopio", "Pohjois-Savo", 62.89, 27.68), ("Joensuu", "Pohjois-Karjala", 62.60, 29.76),
    ("Jyväskylä", "Keski-Suomi", 62.24, 25.75), ("Seinäjoki", "Etelä-Pohjanmaa", 62.79, 22.84),
    ("Ilmajoki", "Etelä-Pohjanmaa", 62.73, 22.58), ("Ylistaro", "Etelä-Pohjanmaa", 62.94, 22.51),
    ("Kauhava", "Etelä-Pohjanmaa", 63.10, 23.06), ("Närpiö", "Pohjanmaa", 62.47, 21.34),
    ("Vaasa", "Pohjanmaa", 63.10, 21.62), ("Kokkola", "Keski-Pohjanmaa", 63.84, 23.13),
    ("Ylivieska", "Pohjois-Pohjanmaa", 64.08, 24.55), ("Ruukki", "Pohjois-Pohjanmaa", 64.67, 25.10),
    ("Oulu", "Pohjois-Pohjanmaa", 65.01, 25.47), ("Tyrnävä", "Pohjois-Pohjanmaa", 64.76, 25.65),
    ("Kajaani", "Kainuu", 64.23, 27.73), ("Tornio", "Lappi", 65.85, 24.15),
    ("Rovaniemi", "Lappi", 66.50, 25.73), ("Sodankylä", "Lappi", 67.42, 26.59),
    ("Mariehamn", "Åland", 60.10, 19.94),
]


def find(query: str) -> list[dict]:
    q = query.strip().lower()
    hits = [p for p in PLACES if q in p[0].lower() or q in p[1].lower()]
    hits.sort(key=lambda p: (not p[0].lower().startswith(q), p[0]))
    return [{"label": f"{n}, {r}", "name": n, "region": r, "lat": la, "lon": lo, "source": "offline gazetteer"}
            for n, r, la, lo in hits]
