# Field data

Reads one kind of data for a point in Finland from the best available source through the unified data layer: national institutes first, European services as fallback and gap fill.

| | |
|---|---|
| Name on the reference site | none (new for Finland) |
| Suggested name for ours | `get_field_data` |
| Group | Look up |
| Changes data | No |
| Starter code | Built: `agent/tools/data.py` |

## Use it when

- The grower asks for one specific kind of data: river levels, the declared parcel, drone zones, vegetation index, regional yields, input prices, or a weather series for chosen dates
- An answer needs to say where a number came from and how much to trust it

## Do not use it when

- The question is broad ("tell me about this place"): use `get_field_environment`
- The question is about irrigation amounts: use `generate_irrigation_advice`

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `variable` | string | yes | `weather.daily`, `weather.forecast`, `soil.class`, `climate.monthly`, `groundwater.level`, `context.areas`, `drought.index`, `hydrology.discharge`, `hydrology.water_level`, `land.parcel`, `airspace.uas_zones`, `vegetation.index`, `stats.crop_yield`, `stats.input_prices` |
| `lat`, `lon` | number | for point data | Decimal degrees |
| `start`, `end` | date | no | Series only; default last 30 days (forecast: next 7) |
| `region` | string | no | Statistics region, e.g. `MK17` |
| `year` | integer | no | Parcel year |

## Returns

`data` (series trimmed to the last 60 rows), `quality` (provider, kind, confidence 0 to 1, flags such as `sample`, `fallback`, `gap_filled`, `stale_cache`, `incomplete`, and contributors), `sources` (dataset and licence) and `tried` (each provider asked, with outcome and reason). The assistant says so when data is sample, modelled or filled.

## Example input

```json
{
  "variable": "weather.daily",
  "lat": 60.81,
  "lon": 23.49
}
```
