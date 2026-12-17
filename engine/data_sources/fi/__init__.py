"""Adapters for Finnish public data. Each module turns one provider's format into plain Python rows.

Analogy: each adapter is an interpreter at a border crossing. The provider speaks its own format
(WFS XML, GeoJSON in TM35FIN), the engine speaks DayWeather and SoilProfile, and nothing past the
adapter needs to know where the data came from.
"""
