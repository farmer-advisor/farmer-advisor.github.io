# Weather, forecast and alerts

Returns recent weather and the 7-day forecast.

| | |
|---|---|
| Name on the reference site | `get_weather_conditions` |
| Suggested name for ours | `get_weather_conditions` |
| Group | Look up |
| Changes data | No |
| Starter code | `GET /api/explorer/weather` and `/forecast` |

## Use it when

- The user asks about rain, temperature or alerts

## Do not use it when

- The user asks how much to irrigate; use the advice tool

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | yes | -90 to 90 |
| `lon` | number | yes | -180 to 180, negative west |
| `days` | integer | no | 1 to 90, default 7 |
| `stationId` | string | no | 3 digits |

## Returns

Stations with match quality, latest observation, gauge and radar rain, temperatures, forecast, alerts.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49,
  "days": 7
}
```

## Often followed by

- `generate_irrigation_advice`
