# Data sources

| Source | Service seen | Supplies | Update | Terms noted by the site |
|---|---|---|---|---|
| FAWN, UF/IFAS | fawn.ifas.ufl.edu | Station weather, station ET, soil moisture | 15 minutes | No licence published. Get written permission before public redistribution |
| NOAA NWS | Not checked | Forecast, rain amount, forecast ET, alerts | Several times a day | Public domain |
| USDA NRCS SSURGO | sdmdataaccess.sc.egov.usda.gov | Map units, components, horizons | Yearly | Public, credit USDA-NRCS |
| USGS Water Data | Not checked | Well levels | Daily or periodic | Public domain; recent values provisional |
| Iowa Environmental Mesonet | Not checked | Radar rain at a point | Hourly and daily | Open, credit required |
| PRISM through ACIS | Not checked | Monthly and annual rain, normals | Monthly | Free with citation |
| US Drought Monitor | ndmcgeodata.unl.edu (map) | Drought by county | Weekly, Thursday | Free with the stated credit line |
| FEMA NFHL | hazards.fema.gov | Flood zone | As maps change | Public domain |
| FDEP | ca.dep.state.fl.us | Basin plans, springs, impaired waters | As plans change | Florida public records |
| NRCS SCAN | Not checked | Soil moisture at three checking sites | Not stated | Not stated |
| OpenFreeMap | tiles.openfreemap.org | Street map | n/a | OpenStreetMap licence, credit required |

"Not checked" means the exact address was not recorded. Look it up in the provider's documentation.

## Adapter rules

1. One adapter per provider. Only the adapter knows the provider's format.
2. Convert to metric at the edge and write each conversion into `notes`.
3. Attach provenance to every result: source, URL, time, licence, attribution, cache age and content hash.
4. Keep missing values as null.
5. If a provider fails, return an `error` section and let the others load.

## Conversions noted on the site

- Temperature: (F - 32) x 5/9. Rain: inches x 25.4. Wind: mph x 0.44704.
- Solar: daily mean W/m2 x 0.0864 gives MJ/m2 per day.
- Wind is measured at 10 m and must be adjusted to 2 m for FAO-56.
- Daily radar rain uses US Central calendar days; station rain uses local days.
