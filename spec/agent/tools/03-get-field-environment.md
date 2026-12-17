# Field overview

Gives one overview of a point.

| | |
|---|---|
| Name on the reference site | `get_field_environment` |
| Suggested name for ours | `get_field_environment` |
| Group | Look up |
| Changes data | No |
| Starter code | Built: `agent/tools/overview.py` |

## Use it when

- The question is broad, such as "tell me about this spot"

## Do not use it when

- Only one topic is needed; use that topic's tool

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | yes | -90 to 90 |
| `lon` | number | yes | -180 to 180, negative west |

## Returns

County, soil, recent weather, forecast, alerts, nearest well, regulated areas, flood zone, drought, rain against normal. Each statement names its kind and basis.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49
}
```

## Often followed by

- `get_field_soil_profile`
- `generate_irrigation_advice`
