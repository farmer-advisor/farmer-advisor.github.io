"""What each European source offers a Finnish field, how to get in, and on what terms.

Checked against provider documentation on 2026-12-17. Re-check before public release: terms and
endpoints move (SoilGrids REST, for example, was paused when checked).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Access


@dataclass(frozen=True)
class SourceInfo:
    id: str
    name: str
    institute: str
    supplies: list[str]
    access: Access
    credentials: list[str]          # environment variables the connector reads
    licence: str
    attribution: str
    formats: list[str]
    resolution: str
    update: str
    finland_notes: str
    docs: str
    module: str
    status: str = "implemented"
    caveats: list[str] = field(default_factory=list)


SOURCES: dict[str, SourceInfo] = {s.id: s for s in [
    SourceInfo(
        id="cdse",
        name="Copernicus Data Space Ecosystem: Sentinel-2 L2A, Sentinel-1 GRD, CLMS HR-VPP",
        institute="European Commission / ESA (Copernicus)",
        supplies=["field NDVI / NDMI time series", "Sentinel-1 VV/VH backscatter series",
                  "scene search (STAC)", "HR-VPP phenology (start/end of season, productivity)"],
        access="free_registration",
        credentials=["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"],
        licence="Copernicus data policy (Reg. (EU) 1159/2013 and 2021/696): free, full and open",
        attribution="Contains modified Copernicus Sentinel data {year}, processed via the Copernicus Data Space Ecosystem",
        formats=["STAC JSON", "Sentinel Hub Statistical API JSON"],
        resolution="10 m (S2), 10-20 m (S1), 10 m HR-VPP",
        update="Sentinel-2 revisit 2-3 days at Finnish latitudes; S1 about 6 days with S1C",
        finland_notes=("Cloud cover in Finland is high from October to March and the sun is too low for "
                       "optical data in mid-winter; use S1 radar for gaps and expect few clear S2 days "
                       "before May. Snow masks fields until about April-May in the south."),
        docs="https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Statistical.html",
        module="cdse",
        caveats=["Statistical API needs an OAuth client (Sentinel Hub dashboard of CDSE); STAC search is anonymous",
                 "Free tier has monthly processing-unit quotas"],
    ),
    SourceInfo(
        id="clms",
        name="Copernicus Land Monitoring Service (CLMS) download API",
        institute="European Environment Agency (EEA)",
        supplies=["CORINE / CLC+ land cover", "HR-VPP", "High Resolution Snow and Ice", "Grassland, Water and Wetness",
                  "Soil moisture (SSM/SWI) via land.copernicus.eu"],
        access="free_registration",
        credentials=["CLMS_SERVICE_KEY_FILE"],
        licence="Copernicus data policy: free, full and open",
        attribution="European Union's Copernicus Land Monitoring Service information",
        formats=["GeoTIFF", "NetCDF", "zip of rasters"],
        resolution="10 m to 1 km depending on product",
        update="Product-specific (yearly HR-VPP, daily snow, 6-yearly CLC)",
        finland_notes="Dataset search is anonymous; downloads clip to a bounding box and arrive asynchronously.",
        docs="https://eea.github.io/clms-api-docs/",
        module="clms",
        caveats=["Downloads are asynchronous: request, poll, then fetch a zip",
                 "Service key login needs PyJWT and cryptography"],
    ),
    SourceInfo(
        id="era5land",
        name="ERA5-Land hourly point time series (Copernicus Climate Data Store)",
        institute="ECMWF for the Copernicus Climate Change Service (C3S)",
        supplies=["daily tmax/tmin, rain, solar radiation, wind, dewpoint", "FAO-56 ET0 computed here",
                  "soil water layers 1-4", "snow depth"],
        access="free_registration",
        credentials=["CDSAPI_KEY (or ~/.cdsapirc)"],
        licence="CC-BY 4.0",
        attribution="Contains modified Copernicus Climate Change Service information {year} (ERA5-Land, DOI 10.24381/ee82e357)",
        formats=["CSV", "NetCDF"],
        resolution="0.1 deg (about 11 km north-south, 5 km east-west at 63N)",
        update="Daily, about 5 days behind real time",
        finland_notes="Best open gap-free history for any Finnish field back to 1950. Accept the dataset licence once in the CDS web page.",
        docs="https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-timeseries",
        module="ecmwf",
        caveats=["Needs the cdsapi package", "Requests queue on the CDS side; minutes, not seconds"],
    ),
    SourceInfo(
        id="ecmwf_open",
        name="ECMWF IFS open-data forecasts",
        institute="ECMWF",
        supplies=["0-15 day forecast of 2 m temperature, precipitation, wind, radiation, dewpoint"],
        access="open",
        credentials=[],
        licence="CC-BY 4.0",
        attribution="Copyright ECMWF {year}. Source: ECMWF open data, licensed under CC-BY 4.0",
        formats=["GRIB2 with JSON-lines index"],
        resolution="0.25 deg (0.1 deg also published)",
        update="4 runs a day (00, 06, 12, 18 UTC); files kept about 4 days",
        finland_notes="Download only the needed fields by byte range from the index. Decoding GRIB needs eccodes.",
        docs="https://www.ecmwf.int/en/forecasts/datasets/open-data",
        module="ecmwf",
        caveats=["GRIB decoding needs the eccodes Python package and library"],
    ),
    SourceInfo(
        id="jrc_mars",
        name="JRC MARS / AGRI4CAST gridded agro-meteorological data",
        institute="European Commission Joint Research Centre (JRC)",
        supplies=["daily 25 km grid weather with ET0 and radiation, from 1979", "MARS crop yield bulletins"],
        access="free_registration_and_request",
        credentials=[],
        licence="Free for non-commercial use after registration on the AGRI4CAST portal (check the portal terms)",
        attribution="Source: European Commission, Joint Research Centre, AGRI4CAST",
        formats=["CSV (semicolon separated)"],
        resolution="25 km grid",
        update="Daily for MARS; archive yearly",
        finland_notes="No public API. Download a grid extract for Finland once and point the parser at the CSV.",
        docs="https://agri4cast.jrc.ec.europa.eu/DataPortal/",
        module="jrc_mars",
        status="parser (manual download)",
    ),
    SourceInfo(
        id="lucas_soil",
        name="LUCAS 2018 topsoil (ESDAC)",
        institute="European Commission JRC, European Soil Data Centre (ESDAC)",
        supplies=["topsoil pH, organic carbon, N, P, K, texture at surveyed points"],
        access="free_registration_and_request",
        credentials=[],
        licence="Free personal licence from ESDAC: no redistribution, aggregate before publishing",
        attribution="The LUCAS 2018 topsoil dataset used in this work was made available by the European Commission through the European Soil Data Centre managed by the Joint Research Centre (JRC)",
        formats=["CSV", "Excel (texture)", "Shapefile"],
        resolution="Points, about 1 per 50-100 km2 of farmland",
        update="Survey years 2009, 2015, 2018, 2022",
        finland_notes="Sparse in Finland; use for context and regional checks, not as the field's soil.",
        docs="https://esdac.jrc.ec.europa.eu/content/lucas-2018-topsoil-data",
        module="soil_eu",
        status="parser (manual download)",
        caveats=["Never ship the raw CSV in the repo or the app: the licence forbids redistribution"],
    ),
    SourceInfo(
        id="soilgrids",
        name="SoilGrids 2.0",
        institute="ISRIC World Soil Information (Wageningen, NL)",
        supplies=["sand, silt, clay, SOC, bulk density, pH by depth (0-200 cm)", "AWC via pedotransfer here"],
        access="open",
        credentials=[],
        licence="CC-BY 4.0",
        attribution="SoilGrids 2.0, ISRIC World Soil Information, CC-BY 4.0",
        formats=["JSON (REST)", "GeoTIFF / WCS"],
        resolution="250 m",
        update="Static",
        finland_notes="Weak on Finnish organic and clay soils; national GTK/Luke soil data should win where it exists.",
        docs="https://docs.isric.org/globaldata/soilgrids/",
        module="soil_eu",
        status="implemented (REST was paused when checked)",
        caveats=["Fair use 5 requests per minute", "REST API paused on 2026-12-17; WCS is the stable route"],
    ),
    SourceInfo(
        id="eumetsat",
        name="EUMETSAT Data Store (ASCAT soil moisture, LST)",
        institute="EUMETSAT",
        supplies=["ASCAT surface soil moisture (12.5 / 25 km)", "land surface temperature"],
        access="free_registration",
        credentials=["EUMETSAT_CONSUMER_KEY", "EUMETSAT_CONSUMER_SECRET"],
        licence="EUMETSAT data policy; most Data Store products free with registration",
        attribution="Contains EUMETSAT data {year}",
        formats=["NetCDF", "BUFR", "native"],
        resolution="12.5-25 km",
        update="Near real time",
        finland_notes="Soil moisture retrievals are flagged under frozen soil and snow (about November to April).",
        docs="https://api.eumetsat.int/data/browse/collections",
        module="eumetsat",
        caveats=["Search and download only; decoding swath products is left to the analyst"],
    ),
    SourceInfo(
        id="eurostat",
        name="Eurostat agricultural statistics",
        institute="Eurostat (European Commission)",
        supplies=["crop area, production and yield by NUTS 2 (apro_cpnh1)", "national crop statistics (apro_cpsh1)",
                  "farm structure, organic area"],
        access="open",
        credentials=[],
        licence="Free reuse with acknowledgement (Commission Decision 2011/833/EU; CC BY 4.0)",
        attribution="Source: Eurostat",
        formats=["JSON-stat 2.0"],
        resolution="Country and NUTS 2",
        update="Yearly",
        finland_notes="Regional yield baselines for barley, oats, wheat, rapeseed and grass in FI19, FI1B, FI1C, FI1D.",
        docs="https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-detailed-guidelines/api-statistics",
        module="eurostat",
    ),
    SourceInfo(
        id="openmeteo", name="Open-Meteo (ECMWF IFS forecast, ERA5/ERA5-Land archive, Copernicus DEM elevation)",
        institute="Open-Meteo (Austria), serving ECMWF and Copernicus data",
        supplies=["daily forecast with chance of rain", "daily history with FAO-56 ET0", "field elevation"],
        access="open", credentials=["OPENMETEO_API_KEY (commercial only)"],
        licence="CC BY 4.0; free API for non-commercial use with a daily cap",
        attribution="Weather data by Open-Meteo.com", formats=["JSON"], resolution="0.1-0.25 deg; DEM 90 m",
        update="Hourly", finland_notes="Last-resort fallback: no key, instant JSON, same ECMWF models.",
        docs="https://open-meteo.com/en/docs", module="openmeteo",
        caveats=["Commercial use needs a paid key", "Not an EU institution; data come from ECMWF/Copernicus"]),
    SourceInfo(
        id="edo", name="European Drought Observatory", institute="EC JRC (Copernicus Emergency Management Service)",
        supplies=["soil moisture anomaly", "Combined Drought Indicator", "SPI", "fAPAR anomaly"],
        access="open", credentials=[], licence="JRC reuse policy (CC BY 4.0)",
        attribution="European Drought Observatory (EDO), Copernicus Emergency Management Service",
        formats=["WMS GetFeatureInfo"], resolution="5 km", update="10-daily",
        finland_notes="Regional drought signal for the explorer context; frozen months give no value.",
        docs="https://drought.emergency.copernicus.eu/data/wms-service", module="edo",
        caveats=["GetFeatureInfo output format is not documented; the parser accepts JSON and text"]),
    SourceInfo(
        id="eea_natura", name="EEA Natura 2000 sites", institute="European Environment Agency",
        supplies=["Natura 2000 site at or near the field"], access="open", credentials=[],
        licence="EEA reuse policy (CC BY 4.0)", attribution="European Environment Agency (EEA), Natura 2000",
        formats=["ArcGIS REST JSON"], resolution="Site polygons", update="Yearly",
        finland_notes="Flags fields where spraying or drainage may need a Natura assessment; SYKE boundaries are newer.",
        docs="https://bio.discomap.eea.europa.eu/arcgis/rest/services/ProtectedSites/Natura2000Sites/MapServer",
        module="eea"),
    SourceInfo(
        id="cams_radiation", name="CAMS solar radiation time series", institute="ECMWF for CAMS (Copernicus)",
        supplies=["daily global and clear-sky radiation from satellite"], access="free_registration",
        credentials=["ADSAPI_KEY"], licence="Copernicus licence (free and open)",
        attribution="Generated using Copernicus Atmosphere Monitoring Service information {year}",
        formats=["CSV"], resolution="Point (satellite pixel)", update="Daily, 2 days behind",
        finland_notes="Covers up to about 65 N only; useful where FMI has no radiation station.",
        docs="https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries", module="cds_family",
        caveats=["Needs cdsapi"]),
    SourceInfo(
        id="c3s_seasonal", name="C3S seasonal forecast anomalies (ECMWF SEAS5)", institute="ECMWF for C3S",
        supplies=["monthly temperature and precipitation anomaly for 1-6 months"], access="free_registration",
        credentials=["CDSAPI_KEY"], licence="CC-BY 4.0",
        attribution="Contains modified Copernicus Climate Change Service information {year}",
        formats=["NetCDF"], resolution="1 deg", update="Monthly (issued on the 13th)",
        finland_notes="Season planning: warmer or wetter than usual ahead. A tendency, never a day forecast.",
        docs="https://cds.climate.copernicus.eu/datasets/seasonal-postprocessed-single-levels", module="cds_family",
        caveats=["Needs cdsapi, xarray and netCDF4"]),
    SourceInfo(
        id="glofas", name="CEMS GloFAS river discharge forecast", institute="ECMWF and JRC for CEMS",
        supplies=["daily river discharge forecast up to 30 days"], access="free_registration",
        credentials=["EWDSAPI_KEY"], licence="CC-BY 4.0", attribution="Copernicus Emergency Management Service, GloFAS",
        formats=["NetCDF"], resolution="0.05 deg", update="Daily",
        finland_notes="Riverside fields only; SYKE flood forecasts are the national source.",
        docs="https://ewds.climate.copernicus.eu/datasets/cems-glofas-forecast", module="cds_family",
        caveats=["Needs cdsapi, xarray and netCDF4", "EFAS (Europe, finer) needs a separate access request"]),
    SourceInfo(
        id="clms_swi", name="CLMS Soil Water Index, Sentinel-2 snow share, Sentinel-3 OLCI, Copernicus DEM (via CDSE)",
        institute="EEA / ESA via the Copernicus Data Space", supplies=["soil water index 5/20/60 day", "snow share of the field",
                                                                     "OLCI chlorophyll index", "field elevation (GLO-30)"],
        access="free_registration", credentials=["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"],
        licence="Copernicus data policy: free, full and open",
        attribution="European Union's Copernicus Land Monitoring Service information; Copernicus Sentinel data {year}",
        formats=["Statistical API JSON"], resolution="12.5 km (SWI), 10 m (snow), 300 m (OLCI), 30 m (DEM)",
        update="10-daily (SWI), per overpass", finland_notes="Snow share tells when fields are free for spring work.",
        docs="https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/CLMS.html", module="cdse"),
]}


def as_table() -> str:
    """Markdown table for docs and for `python -m data_sources.eu sources`."""
    head = "| Source | Institute | Supplies | Access | Licence | Formats | Module |\n|---|---|---|---|---|---|---|"
    rows = [f"| {s.name} | {s.institute} | {'; '.join(s.supplies)} | {s.access.replace('_', ' ')} | {s.licence} | "
            f"{', '.join(s.formats)} | `{s.module}` ({s.status}) |" for s in SOURCES.values()]
    return "\n".join([head, *rows])
