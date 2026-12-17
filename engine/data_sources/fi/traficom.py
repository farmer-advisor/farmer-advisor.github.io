"""Traficom UAS geographical zones (drone airspace), from its machine-readable JSON.

What it gives the advisor: before suggesting a drone flight for crop scouting or spraying, check whether the
field lies in a UAS zone that bans flights or needs an authorisation, and up to which height.

Analogy: each zone is a glass box standing on the map. ``horizontalProjection`` is its footprint,
``lowerLimit``/``upperLimit`` its floor and ceiling, ``restriction`` the sign on the door, and
``applicability`` the opening hours.

Endpoint  https://eservices.traficom.fi/Ilmatilasovellus/api/uas-reservations/json?lang=fi  (checked 2026-12-17)
Format    JSON in the EUROCAE ED-269 layout: {title, description, features: [zone]}. A zone has identifier,
          country, name, type, restriction (e.g. PROHIBITED, REQ_AUTHORISATION, CONDITIONAL, NO_RESTRICTION),
          reason[], applicability[], zoneAuthority[], extendedProperties.exceptionPermit, geometry[] with
          upperLimit, lowerLimit, uomDimensions, upper/lowerVerticalReference, horizontalProjection.
Terms     No open licence is stated. Traficom says the data must not be used unlawfully or in ways that risk
          privacy, and that it is meant to be shown through a user interface. Show zones to the user with the
          link to Traficom; do not resell or republish the raw file. The zones are the legal text published in
          Finlex (regulation OPS M1-29); this file is a convenience copy.
Advice    This check is not a flight authorisation. The pilot must still check the Droneinfo map and NOTAMs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from ._shared import ConnectorError, Licence, Provenance, SourceResult, Transport, debug, default_transport, guarded, point_in_polygon

URL = "https://eservices.traficom.fi/Ilmatilasovellus/api/uas-reservations/json"
LICENCE = Licence("Traficom terms of use (no open licence stated)",
                  "https://traficom.fi/fi/miehittamaton-ilmailu/uas-ilmatilavyohykkeet-koneluettavassa-muodossa",
                  "Source: Finnish Transport and Communications Agency Traficom",
                  notes="Informational only; not a flight authorisation. Check Droneinfo and NOTAMs before flying.")
FT_TO_M = 0.3048
SEVERITY = {"PROHIBITED": 3, "REQ_AUTHORISATION": 2, "CONDITIONAL": 1, "NO_RESTRICTION": 0}


@dataclass
class UasZoneVolume:
    lowerM: Optional[float]
    upperM: Optional[float]
    lowerReference: Optional[str]
    upperReference: Optional[str]
    shape: dict


@dataclass
class UasZone:
    identifier: str
    name: str
    type: Optional[str]
    restriction: str
    reasons: list[str]
    authority: list[str]
    permanent: Optional[bool]
    schedule: list[dict]
    exceptionPermit: Optional[str]
    volumes: list[UasZoneVolume] = field(default_factory=list)

    @property
    def severity(self) -> int:
        return SEVERITY.get(self.restriction, 1)


@dataclass
class ZoneCheck:
    lat: float
    lon: float
    zones: list[UasZone]
    verdict: str
    maxSeverity: int


def _to_m(v: Any, uom: Optional[str]) -> Optional[float]:
    if v in (None, ""):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x * FT_TO_M, 1) if (uom or "M").upper() in ("FT", "F") else x


def _contains(shape: dict, lat: float, lon: float) -> bool:
    kind = (shape.get("type") or "").lower()
    if kind == "polygon":
        return point_in_polygon(lon, lat, shape.get("coordinates") or [])
    if kind == "multipolygon":
        return any(point_in_polygon(lon, lat, p) for p in shape.get("coordinates") or [])
    if kind == "circle":
        center = shape.get("center") or shape.get("coordinates")
        radius = shape.get("radius")
        if not center or radius is None:
            return False
        clon, clat = float(center[0]), float(center[1])
        # local equirectangular distance is fine for zone radii of a few km
        dx = (lon - clon) * 111_320 * math.cos(math.radians(clat))
        dy = (lat - clat) * 110_574
        return math.hypot(dx, dy) <= float(radius)
    debug("traficom: unknown shape type %s", kind)
    return False


def parse_zone(z: dict) -> UasZone:
    app = z.get("applicability") or [{}]
    first = app[0] if app else {}
    permanent = first.get("permanent")
    vols = []
    for g in z.get("geometry") or []:
        uom = g.get("uomDimensions")
        vols.append(UasZoneVolume(lowerM=_to_m(g.get("lowerLimit"), uom), upperM=_to_m(g.get("upperLimit"), uom),
                                  lowerReference=g.get("lowerVerticalReference"),
                                  upperReference=g.get("upperVerticalReference"),
                                  shape=g.get("horizontalProjection") or {}))
    return UasZone(identifier=str(z.get("identifier")), name=z.get("name") or "", type=z.get("type"),
                   restriction=str(z.get("restriction") or "CONDITIONAL"),
                   reasons=list(z.get("reason") or []),
                   authority=[a.get("name", "") for a in z.get("zoneAuthority") or []],
                   permanent=None if permanent is None else str(permanent).upper() in ("YES", "TRUE"),
                   schedule=[s for a in app for s in (a.get("schedule") or [])],
                   exceptionPermit=(z.get("extendedProperties") or {}).get("exceptionPermit"), volumes=vols)


def parse_zones(payload: Any) -> list[UasZone]:
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ConnectorError("traficom", "UAS zone file has no 'features' list", url=URL)
    zones = []
    for z in payload["features"]:
        try:
            zones.append(parse_zone(z))
        except Exception as exc:  # noqa: BLE001 - skip one bad zone, keep the rest
            debug("traficom: skipped zone %s (%s)", z.get("identifier"), exc)
    return zones


def _active(zone: UasZone, when: datetime) -> bool:
    """Permanent zones are always active. Others: if a schedule exists we cannot fully evaluate it here,
    so we report the zone as active (safer) and let the UI show the schedule."""
    return True


def verdict_text(zones: list[UasZone], height_m: float) -> tuple[str, int]:
    if not zones:
        return ("No UAS geographical zone covers this point. Open-category rules still apply "
                f"(max 120 m above ground; you asked about {height_m:.0f} m)."), 0
    worst = max(zones, key=lambda z: z.severity)
    names = ", ".join(sorted({z.name for z in zones}))
    if worst.severity >= 3:
        return f"Flying is prohibited here ({names}).", worst.severity
    if worst.severity == 2:
        return f"An authorisation is needed before flying here ({names}).", worst.severity
    return f"Conditions apply here ({names}); read the zone conditions before flying.", worst.severity


class TraficomConnector:
    def __init__(self, transport: Transport | None = None, lang: str = "fi"):
        self.t = transport or default_transport("traficom")
        self.lang = lang
        self._cache: tuple[list[UasZone], Any] | None = None

    def zones(self, refresh: bool = False) -> SourceResult[list[UasZone]]:
        def run():
            if self._cache is None or refresh:
                payload = self.t.get_json(URL, {"lang": self.lang})
                self._cache = (parse_zones(payload), payload)
            zones, payload = self._cache
            return SourceResult(zones, Provenance.build(LICENCE, source="Traficom", dataset="UAS geographical zones",
                                                        url=f"{URL}?lang={self.lang}", payload=payload))
        return guarded("traficom", run)

    def check_point(self, lat: float, lon: float, height_m: float = 120,
                    when: datetime | None = None) -> SourceResult[ZoneCheck]:
        """Zones whose footprint contains the point and whose vertical band overlaps 0..height_m (AGL)."""
        def run():
            res = self.zones()
            if not res.ok:
                return res
            when_ = when or datetime.now(timezone.utc)
            hits = []
            for z in res.data or []:
                for v in z.volumes:
                    lower = v.lowerM or 0.0
                    if lower > height_m:
                        continue
                    if _contains(v.shape, lat, lon) and _active(z, when_):
                        hits.append(z)
                        break
            text, sev = verdict_text(hits, height_m)
            return SourceResult(ZoneCheck(lat=lat, lon=lon, zones=hits, verdict=text, maxSeverity=sev), res.provenance)
        return guarded("traficom", run)
