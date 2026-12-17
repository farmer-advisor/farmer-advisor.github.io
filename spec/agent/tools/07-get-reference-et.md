# Reference crop water demand

Returns daily reference evapotranspiration (ET).

| | |
|---|---|
| Name on the reference site | `get_reference_et` |
| Suggested name for ours | `get_reference_et` |
| Group | Look up |
| Changes data | No |
| Starter code | `evapotranspiration.reference_et` |

## Use it when

- The user asks how much water the weather demands

## Do not use it when

- The user wants their crop's use; reference ET is for grass

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | yes | -90 to 90 |
| `lon` | number | yes | -180 to 180, negative west |
| `days` | integer | no | 1 to 90, default 7 |
| `includeForecast` | boolean | no | Default true |
| `stationId` | string | no | 3 digits |

## Returns

Calculated FAO-56 ET, the station network's own ET, totals, optional 7-day forecast ET.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49,
  "days": 14
}
```

## Often followed by

- `simulate_soil_water`
