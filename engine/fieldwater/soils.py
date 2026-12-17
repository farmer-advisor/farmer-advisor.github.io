"""Finnish soil texture classes and the water each holds.

The soil fertility test (viljavuustutkimus) that most Finnish farms run every five years names the
texture class of each parcel, so growers usually know it. That makes the class a better first input
than a national soil map, which is coarse for single fields.

Values are volumetric water content (%) at field capacity and wilting point.
ASSUMPTION: typical values gathered from Finnish irrigation guidance and soil physics texts. They are
starting points; a measured water retention curve for the field replaces them.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SoilClass:
    id: str
    name_fi: str
    code_fi: str          # abbreviation used in soil test reports
    label: str
    fc_pct: float         # field capacity, % by volume
    wp_pct: float         # wilting point, % by volume
    hydrologic_group: str  # for the curve-number runoff estimate
    max_root_mm: float     # depth roots usually reach before a dense or cold layer

    @property
    def awc_mm_per_mm(self) -> float:
        return (self.fc_pct - self.wp_pct) / 100


SOIL_CLASSES: dict[str, SoilClass] = {s.id: s for s in [
    SoilClass("sand", "Hiekka", "Hk", "Sand", 12, 4, "A", 600),
    SoilClass("coarse_fine_sand", "Karkea hieta", "KHt", "Coarse fine sand", 20, 6, "A", 700),
    SoilClass("fine_fine_sand", "Hieno hieta", "HHt", "Fine fine sand", 28, 8, "B", 800),
    SoilClass("silt", "Hiesu", "Hs", "Silt", 34, 10, "B", 800),
    SoilClass("clay_silt", "Hiesusavi", "HsS", "Silty clay", 38, 18, "C", 700),
    SoilClass("clay", "Aitosavi", "AS", "Clay", 42, 26, "D", 600),
    SoilClass("moraine", "Moreeni", "Mr", "Till (moraine)", 22, 8, "B", 600),
    SoilClass("mull", "Multa", "Mm", "Mull (organic topsoil)", 45, 15, "B", 600),
    SoilClass("peat", "Turve", "Tvs", "Peat", 55, 25, "C", 500),
]}


def soil_class(class_id: str) -> SoilClass:
    try:
        return SOIL_CLASSES[class_id]
    except KeyError:
        raise KeyError(f"Unknown soil class '{class_id}'. Known: {', '.join(SOIL_CLASSES)}") from None


# GTK soil map names (maalaji) mapped to the closest texture class. GTK maps describe the parent
# material below the plough layer, so treat this as a hint and prefer the soil test result.
GTK_TO_CLASS = {
    "hiekka": "sand", "sora": "sand", "karkea hieta": "coarse_fine_sand", "hieta": "fine_fine_sand",
    "hieno hieta": "fine_fine_sand", "hiesu": "silt", "savi": "clay", "liejusavi": "clay",
    "hiesusavi": "clay_silt", "moreeni": "moraine", "hiekkamoreeni": "moraine", "turve": "peat",
    "rahkaturve": "peat", "saraturve": "peat", "lieju": "mull",
}


def class_from_gtk_name(name: str) -> str | None:
    n = name.strip().lower()
    if n in GTK_TO_CLASS:
        return GTK_TO_CLASS[n]
    for key in sorted(GTK_TO_CLASS, key=len, reverse=True):  # longest match first, so "hiesusavi" beats "savi"
        if key in n:
            return GTK_TO_CLASS[key]
    return None
