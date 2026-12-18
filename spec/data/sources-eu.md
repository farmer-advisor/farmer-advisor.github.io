# European data sources for Finnish fields

Checked against provider documentation on 17 December 2026. Code: `engine/data_sources/eu/`.
Tests: `engine/data_sources/tests/test_eu_sources.py` (recorded-format fixtures, no network).

![How the European sources reach the advisor](eu-sources.svg)

Rule of thumb: the Finnish national services (FMI, GTK, MML, Luke, SYKE) answer first because they
are measured locally and in finer detail. The European sources fill gaps, stand in when a national
service fails, and add what Finland does not publish openly per field (satellite vegetation series,
gap-free reanalysis, EU-wide crop statistics).

## Survey

| Source | Institute | What a Finnish field gets | Access | Licence and credit | Format | Connector |
|---|---|---|---|---|---|---|
| Copernicus Data Space Ecosystem | EC / ESA | NDVI and NDMI per field (Sentinel-2 L2A, clouds and snow masked); Sentinel-1 VV/VH in dB; scene search; HR-VPP season start, end, peak and productivity | Free account. STAC search is anonymous. Statistical API needs an OAuth client | Copernicus policy, free and open. "Contains modified Copernicus Sentinel data [year]" | STAC JSON, Statistical API JSON | `cdse.py` |
| Copernicus Land Monitoring Service | EEA | CORINE / CLC+, HR-VPP, snow, grassland, water and wetness, soil moisture rasters clipped to a box | Catalogue anonymous. Download needs a service key (JWT, RS256) | Copernicus policy. "European Union's Copernicus Land Monitoring Service information" | GeoTIFF, NetCDF (zip) | `clms.py` |
| ERA5-Land point time series | ECMWF for C3S | Hourly weather since 1950 on a 0.1 deg grid; daily tmax/tmin, rain, radiation, wind, dewpoint, snow, soil water; FAO-56 ET0 computed here | Free CDS account, accept the licence once on the dataset page | CC-BY 4.0. DOI 10.24381/ee82e357 | CSV, NetCDF | `ecmwf.py` (`Era5LandClient`) |
| IFS open-data forecast | ECMWF | 0.25 deg forecast to 10-15 days, 4 runs a day | Open, no account | CC-BY 4.0. "Copyright ECMWF [year]" | GRIB2 with JSON-lines index | `ecmwf.py` (`OpenForecastClient`) |
| AGRI4CAST gridded agro-meteo (JRC MARS) | EC JRC | Daily 25 km weather with ET0 and radiation since 1979; the grid the EU yield forecasts use | Registration and request on the portal; no API | Portal terms. "Source: European Commission, JRC, AGRI4CAST" | Semicolon CSV | `jrc_mars.py` (parser) |
| SoilGrids 2.0 | ISRIC | Sand, silt, clay, SOC, bulk density, pH and water retention to 2 m at 250 m; AWC for the engine | Open. Fair use 5 requests a minute. **REST paused when checked**; WCS works | CC-BY 4.0 | JSON, GeoTIFF/WCS | `soil_eu.py` (`SoilGridsClient`) |
| LUCAS 2018 topsoil | EC JRC ESDAC | pH, organic carbon, N, P, K, texture at survey points | Registration and request form | Personal licence. No redistribution, aggregate before publishing | CSV, Excel, Shapefile | `soil_eu.py` (`LucasTopsoil`, parser) |
| EUMETSAT Data Store | EUMETSAT | ASCAT soil moisture (12.5 and 25 km), Metop daily LST | Search anonymous; download needs consumer key and secret | EUMETSAT data policy. "Contains EUMETSAT data [year]" | NetCDF, BUFR | `eumetsat.py` |
| Eurostat | EC Eurostat | Crop area, yield and production by NUTS 2 (`apro_cpnh1`) and nationally (`apro_cpsh1`) | Open | Free reuse, "Source: Eurostat" | JSON-stat 2.0 | `eurostat.py` |

## Finnish caveats that shape the connectors

- **Dark and cloudy half year.** Optical Sentinel-2 gives few clear views from October to March and none
  in the polar night. The connector drops intervals with less than half of the field clear and warns when
  nothing is left; Sentinel-1 radar is the fallback.
- **Snow and frozen soil.** SCL class 11 (snow) is masked in NDVI. ASCAT soil moisture is unreliable over
  frozen or snow-covered ground, roughly November to April.
- **Local days.** ERA5-Land and ECMWF are in UTC; hours are grouped into Europe/Helsinki days, and each
  hourly flux is booked to the hour it ends, so a day's rain matches FMI's local-day totals.
- **Accumulations.** ERA5-Land precipitation and radiation accumulate since 00 UTC. The parser detects this
  and de-accumulates; already-hourly values are summed. Forecast fields accumulate from the run start.
- **Soil.** SoilGrids is weak on Finnish clays and organic soils. Texture is mapped to the nearest
  Finnish class (`fieldwater.soils`) only when GTK has no answer, and the farm's soil test class wins.

## Credentials and optional packages

| Source | Environment | Package |
|---|---|---|
| CDSE Statistical API | `CDSE_CLIENT_ID`, `CDSE_CLIENT_SECRET` (Sentinel Hub dashboard > OAuth clients) | none |
| ERA5-Land | `CDSAPI_KEY` (and `CDSAPI_URL`) or `~/.cdsapirc` | `cdsapi` |
| ECMWF open data | none | `eccodes` to decode GRIB2 |
| CLMS download | `CLMS_SERVICE_KEY_FILE` (path to the service key JSON) | `pyjwt[crypto]` |
| EUMETSAT download | `EUMETSAT_CONSUMER_KEY`, `EUMETSAT_CONSUMER_SECRET` | none |

Never commit keys or the LUCAS data. Put keys in the environment or a local `.env` that git ignores.

## Turning it on in the app

```bash
FIELD_DATA=live FIELD_EU=1 PYTHONPATH=engine:api uvicorn main:app --port 8000
```

`LiveEuSource` in `api/datasource.py` keeps FMI, GTK and MML first and uses the European sources as
follows. Every switch adds a warning that names the source, so the receipt shows who answered.

| App question | First | European role |
|---|---|---|
| Daily weather | FMI station | ERA5-Land fills missing days, or answers alone if FMI fails |
| Forecast | FMI point forecast | ECMWF IFS open data if FMI fails (no chance of rain) |
| Soil class | GTK soil map | SoilGrids texture mapped to a Finnish class if GTK has no answer |
| Climate (explorer) | sample normals | ERA5-Land 1991-2020 monthly normal and this and last year |

## Debugging

- `PYTHONPATH=engine python -m data_sources.eu check` lists which sources have credentials and packages.
- `PYTHONPATH=engine python -m data_sources.eu try eurostat` (or `cdse-stac`, `cdse-ndvi`, `era5land`,
  `ecmwf-open`, `soilgrids`, `clms`, `eumetsat`, `openmeteo`, `edo`, `natura`, `cams`, `seasonal`, `glofas`, `cdse-swi`, `cdse-snow`, `cdse-dem`) makes one small live call and prints the result or error.
- `FIELD_DEBUG=1` logs each request (secrets masked), its status, time and size, and adds the URL to errors.
- Errors never raise out of a connector's public call: look at `result.error` (`source`, `message`,
  `status`, `retryable`). Missing credentials and packages say exactly what to set or install.

## Round 2 additions (18 December 2026)

| Source | Institute | What a Finnish field gets | Access | Licence and credit | Connector |
|---|---|---|---|---|---|
| Open-Meteo | Open-Meteo, serving ECMWF and Copernicus | ECMWF IFS daily forecast with chance of rain, ERA5-Land daily history with ET0, elevation (Copernicus DEM GLO-90) | Open, no key (non-commercial cap); `OPENMETEO_API_KEY` for commercial | CC BY 4.0, "Weather data by Open-Meteo.com" | `openmeteo.py` |
| European Drought Observatory | JRC, CEMS | Soil moisture anomaly and Combined Drought Indicator at the field | Open WMS | JRC reuse (CC BY 4.0) | `edo.py` |
| Natura 2000 sites | EEA | Whether the field is in or near a Natura 2000 site | Open ArcGIS REST | EEA reuse (CC BY 4.0) | `eea.py` |
| CAMS solar radiation | ECMWF for CAMS | Daily global radiation from satellite, up to about 65 N | Free ADS account, `ADSAPI_KEY` | Copernicus licence | `cds_family.py` |
| C3S seasonal anomalies | ECMWF for C3S | Temperature and rain tendency for the next 1-6 months | Free CDS account | CC-BY 4.0 | `cds_family.py` |
| GloFAS discharge | ECMWF and JRC for CEMS | River discharge forecast for riverside fields | Free EWDS account, `EWDSAPI_KEY` | CC-BY 4.0 | `cds_family.py` |
| CLMS Soil Water Index | EEA via CDSE | Soil water index with 5, 20 and 60 day memory (12.5 km) | CDSE OAuth client | Copernicus policy | `cdse.py` |
| Sentinel-2 snow share, Sentinel-3 OLCI, Copernicus DEM GLO-30 | ESA via CDSE | Snow-free date of the field, regional chlorophyll, field elevation | CDSE OAuth client | Copernicus policy | `cdse.py` |
| Eurostat presets | Eurostat | Organic area, fertiliser use, crop prices, farm land use, in addition to crop production | Open | Free reuse | `eurostat.py` |

Fallback chains inside `EuData` (used by `LiveEuSource` when FMI fails or has gaps):

- History: ERA5-Land through the CDS, then the same ERA5-Land through Open-Meteo.
- Forecast: ECMWF open-data GRIB (needs eccodes), then the same IFS run through Open-Meteo, which also
  carries a chance of rain.
- Explorer context: drought level from EDO and Natura 2000 from the EEA, each failing on its own.

Not taken on: EFAS (finer than GloFAS but needs a separate access request), H SAF products (FTP with
a separate account; ASCAT soil moisture is covered through the EUMETSAT Data Store), and JRC MARS
bulletins (PDF only).

## Not covered yet

- HR-VPP and CLMS rasters decoded locally (needs rasterio); today they are requested and downloaded.
- Live verification: this build environment could not reach the providers, so every connector is tested
  against recorded-format fixtures. Run the `try` commands above on a machine with internet first.
