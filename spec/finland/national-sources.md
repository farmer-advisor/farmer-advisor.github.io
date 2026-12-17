# Finnish national data sources

The core build connected FMI (weather), MML (place search) and GTK (soil). This page covers the five national
sources added next to them in `engine/data_sources/fi/`. Every endpoint, layer name and field name below was
checked against the live service on 2026-12-17 by reading it through a web fetch. The cloud build machine
cannot open Finnish hosts directly, so run `scripts/check_live_sources.py` once on your own machine.

![How the national sources flow into the advisor](national-sources.svg)

## The five connectors

| Module | Provider | What the advisor gets | Endpoint | Format | Licence |
|---|---|---|---|---|---|
| `ruokavirasto.py` | Finnish Food Authority | The declared crop parcel at a point: boundary, area, crop code, organic flag | `https://inspire.ruokavirasto-awsa.com/geoserver/wfs` (WFS 2.0.0) | GeoJSON, EPSG:3067 | CC BY 4.0 |
| `syke.py` | Finnish Environment Institute | Nearest river or lake station: discharge, water level, runoff, evaporation, snow | `https://rajapinnat.ymparisto.fi/api/Hydrologiarajapinta/1.2/odata/` | OData JSON, pages with `odata.nextLink` | CC BY 4.0 |
| `luke.py` | Natural Resources Institute Finland | Regional yields per crop (kg/ha, area, total), forecasts, irrigation statistics | `https://statdb.luke.fi/PxWeb/api/v1/en/LUKE/` | PxWeb JSON (POST query) | CC BY 4.0 |
| `statfi.py` | Statistics Finland | Index of purchase prices of farm inputs (fertiliser, energy, seed, feed) | `https://pxdata.stat.fi/PxWeb/api/v1/en/StatFin/` | PxWeb JSON | CC BY 4.0 |
| `traficom.py` | Transport and Communications Agency | UAS (drone) zones over a field: prohibited, authorisation needed, conditions | `https://eservices.traficom.fi/Ilmatilasovellus/api/uas-reservations/json` | ED-269-style JSON, WGS84 | Own terms, see below |

`pxweb.py` is the shared PxWeb client for Luke and Statistics Finland. `_shared.py` holds the result type,
provenance, error handling and geometry helpers. HTTP goes through the core build's `http.py`, which got a
`post_json` function for PxWeb queries.

## Details that matter

**Ruokavirasto.** Layers are named per year:
`inspire:LandUse.ExistingLandUse.GSAAAgriculturalParcel.<YEAR>` for declared crop parcels (kasvulohkot) and
`inspire:LC.LandCoverSurfaces.LPIS.<YEAR>` for reference parcels (peruslohkot). Years 2020 to 2025 are online,
about 985,000 crop parcels for 2025. The service only offers EPSG:3067, so the connector converts the point
with `tm35fin.py`, asks for a 300 m box and finds the parcel that contains the point. Fields used:
`KASVIKOODI`, `KASVIKOODI_SELITE_FI/SV`, `PINTA_ALA` (ha), `PERUSLOHKOTUNNUS`, `LOHKONUMERO`, `LUOMUVILJELY`.
The open layer carries no farmer identity; do not join it with other data to identify a person.

**Syke.** Entities include `Paikka` (stations), `Virtaama`, `Vedenkorkeus`, `Valuma`, `Haihdunta`,
`LumiPiste`, `SadantaAlue`, `LampoPintavesi` and `Jaanpaksuus`. Records use `Paikka_Id`, `Aika`, `Arvo`,
`Laatu`; station coordinates `KoordErTmIta`/`KoordErTmPohj` are EPSG:3067. **Groundwater levels and soil
moisture are not in this API**, so the explorer's groundwater section stays on sample data for now. Syke asks
app builders to tell them about the app through the feedback link on its open web services page.

**Luke.** Yield table `maa/sattil/0200_sattil.px` covers the latest two years; `0100_sattil.px` covers
2023-24. Variables: `A` year, `MK` region (`SSS` whole country, `MK01` to `MK21`), `INFO` measure, `TUOTT`
production method, `LJ` species. The connector finds measures and crops by their text, because codes can
change between releases. Irrigation tables are under `maa/vilhoi/`.

**Statistics Finland.** Limits: 30 queries per 10 seconds and about 100,000 cells per query; the client
refuses bigger queries before sending them. Table files get renamed now and then; `find_tables("ttohi")`
lists the current ones.

**Traficom.** The JSON has `features[]` with `identifier`, `name`, `restriction`, `applicability`,
`geometry[].horizontalProjection` (polygon or circle) and height limits in metres or feet. No open licence is
published. Traficom says the data must not be used unlawfully or in ways that risk privacy, and that it is
meant to be read through a user interface. The app shows the verdict with the source, and never claims it is a
flight permission. The legal zones are in Finlex regulation OPS M1-29.

## API routes

All five work only with `FIELD_DATA=live`. In sample mode they answer `status: "sample_mode"` without touching
the network.

| Route | Connector |
|---|---|
| `GET /api/explorer/parcel?lat&lon&year` | Ruokavirasto |
| `GET /api/explorer/drone-zones?lat&lon&heightM` | Traficom |
| `GET /api/explorer/hydrology?lat&lon&days` | Syke |
| `GET /api/explorer/regional-yields?region&crop&year` | Luke |
| `GET /api/explorer/input-prices?item&periods` | Statistics Finland |

A failing provider gives `status: "error"` (or `"partial"`) with an `errors` list holding the provider, the
request URL and a hint. Set `FIELD_DEBUG=1` to log every request and add the traceback to the error.

## Not connected, and why

| Source | Reason |
|---|---|
| Syke groundwater levels (POVET) | Not in the open hydrology API; the groundwater transfer API carries batches, not a level series |
| Syke context layers (groundwater areas, Natura 2000, flood risk) | Next step: WFS layers on `paikkatieto.ymparisto.fi` for the explorer's context section |
| Ruokavirasto plant protection product register | No open API found |
| Copernicus, ECMWF, JRC, ESDAC, EUMETSAT | Covered by the European connectors work |
