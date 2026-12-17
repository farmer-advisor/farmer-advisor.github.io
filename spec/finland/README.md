# Field advisor for Finland

This folder describes how the kit was adapted from the Florida reference site to Finland: the domain model, the data sources, what is verified and what is still an assumption. The rest of `spec/` still documents the reference site.

![Architecture](architecture.svg)

## Domain model first

The engine works with a small set of concepts. Finland changed what fills them, not the concepts themselves.

| Concept | Florida reference | Finland |
|---|---|---|
| Coverage area | Florida bounding box | Finland polygon including Åland (`engine/data_sources/fi/region.py`) |
| Crop | Snap bean, bell pepper | Potato, strawberry, carrot, onion, cabbage, spring barley, spring wheat, oats |
| Soil | USDA SSURGO map units | Texture class from the farm's soil test (viljavuustutkimus), with the GTK soil map as fallback |
| Weather | FAWN stations, NWS forecast | FMI daily observations and point forecast |
| Reference ET | Full FAO-56 Penman-Monteith | FAO-56 Penman-Monteith with the FAO-56 missing-data method (most FMI stations do not measure radiation) |
| Irrigation system | Drip, sprinkler, pivot | Adds the travelling gun (sadetuskone), the common system for Finnish potato |
| Season | All year | 15 April to 15 October; outside it the advisor declines |
| Extra indicators | Freeze alerts | Effective temperature sum (above 5 °C) and frost nights |
| Units | US or metric | Metric only; field area in hectares |

An analogy for the soil choice: a national soil map is like a weather forecast for a whole county, while the soil test report is like a thermometer in your own field. When the grower has the report, the advisor uses it.

## Data sources in this core build

| Source | Used for | Status | Licence |
|---|---|---|---|
| FMI open data WFS (`fmi::observations::weather::daily::simple`) | Daily rain, temperatures, snow | Parser tested on the documented format; live call not yet run from here | CC BY 4.0 |
| FMI forecast WFS (`fmi::forecast::edited::weather::scandinavia::point::simple`, HARMONIE fallback) | 7-day forecast, frost nights | Parameter names need one live check | CC BY 4.0 |
| MML geocoding (Pelias) | Place search | Needs `MML_API_KEY`; offline gazetteer otherwise | CC BY 4.0 |
| GTK soil WFS | Soil class when the grower does not know it | Layer name needs one live check (`GTK_SOIL_LAYER`) | GTK open licence |
| Ruokavirasto, Syke, Luke, Tilastokeskus, Traficom | Field parcels, river levels and flow, regional yields, input prices, drone zones | Connected (live mode); see [national-sources.md](national-sources.md) | CC BY 4.0 (Traficom: own terms) |
| Copernicus, ECMWF, JRC, ESDAC, EUMETSAT | Satellite vegetation, reanalysis, drought, soil hydraulics | Planned in the European connectors work | various |

The cloud machine that built this could not reach Finnish hosts, so no live response has been seen yet. Run the check below once on your own machine.

## Going live

```bash
pip install -r requirements.txt
export MML_API_KEY=...            # optional, from the MML open data portal
PYTHONPATH=engine:api:. python scripts/check_live_sources.py --lat 60.81 --lon 23.49
FIELD_DATA=live PYTHONPATH=engine:api:. uvicorn main:app --port 8000
```

`check_live_sources.py` prints each provider's answer, and when a query is rejected it prints the service's own description so a wrong parameter or layer name is quick to fix. Set `FIELD_DEBUG=1` for full tracebacks and request URLs (API keys are masked).

## Assumptions to confirm with Finnish experts

- **Soil water per texture class** (`engine/fieldwater/soils.py`): typical values, to be checked against Luke or ProAgria guidance.
- **Crop stage lengths and root depths** (`engine/fieldwater/evapotranspiration.py`): FAO-56 values shortened for a Finnish season.
- **Frost damage temperatures** per crop and the "possible frost" threshold of +3 °C screen temperature.
- **Travelling gun efficiency** of 70%.
- **Chance of rain** in the FMI forecast is estimated from the number of wet hours.
- **Season window** of 15 April to 15 October.

## What is still sample data

Groundwater, context (groundwater areas, Natura 2000, flood risk, drought) and climate normals return synthetic Finnish-shaped data in both modes, with a `not_connected` warning in live mode. They are the first targets for the national and European connector work.
