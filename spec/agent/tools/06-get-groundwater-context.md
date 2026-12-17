# Groundwater wells

Describes monitoring wells near a point.

| | |
|---|---|
| Name on the reference site | `get_groundwater_context` |
| Suggested name for ours | `get_groundwater_context` |
| Group | Look up |
| Changes data | No |
| Starter code | `GET /api/explorer/groundwater` |

## Use it when

- The user asks about groundwater level or trend

## Do not use it when

- The user wants the water table under the field; a well cannot show that

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | yes | -90 to 90 |
| `lon` | number | yes | -180 to 180, negative west |
| `radiusKm` | number | no | 1 to 50, default 15 |

## Returns

Distance, latest depth with date and approval, 30-day change, monthly medians, long-term trend.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49,
  "radiusKm": 25
}
```

## Often followed by

- None
