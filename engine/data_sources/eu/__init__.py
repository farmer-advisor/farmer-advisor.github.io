"""European data sources for Finnish fields.

| Module     | Source                                                   | Gives the advisor                      |
|------------|----------------------------------------------------------|----------------------------------------|
| cdse       | Copernicus Data Space (Sentinel-2, Sentinel-1, HR-VPP)    | field NDVI/NDMI, radar, phenology      |
| clms       | Copernicus Land Monitoring Service API (EEA)              | land cover, snow, phenology rasters    |
| ecmwf      | ERA5-Land (C3S CDS) and ECMWF IFS open data               | daily history, ET0, 10-day forecast    |
| jrc_mars   | JRC MARS / AGRI4CAST 25 km grid (manual download)         | EU crop-model weather incl. ET0        |
| soil_eu    | SoilGrids 2.0 (ISRIC), LUCAS topsoil (ESDAC)              | texture, SOC, pH, AWC by pedotransfer  |
| eumetsat   | EUMETSAT Data Store                                       | ASCAT soil moisture, LST products      |
| eurostat   | Eurostat dissemination API                                | regional crop area, yield, production  |
| source     | EuData: the above in the app's row shapes                 | plugs into api/datasource.py           |

Every public call returns a SourceResult (data, provenance, error, warnings) and never raises for
provider trouble, so one failing source never blocks the others. Set FIELD_DEBUG=1 for request logs.
Run `PYTHONPATH=engine python -m data_sources.eu check` to see which sources are configured.
"""
from .catalogue import SOURCES
from .models import BBox, DailyMet, Point, Provenance, SourceResult

__all__ = ["SOURCES", "BBox", "DailyMet", "Point", "Provenance", "SourceResult"]
