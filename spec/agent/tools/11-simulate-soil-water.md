# Soil-water simulation

Shows the day-by-day water balance.

| | |
|---|---|
| Name on the reference site | `simulate_soil_water` |
| Suggested name for ours | `simulate_soil_water` |
| Group | Decide |
| Changes data | No |
| Starter code | `advisor.prepare` returns past days; add runoff and drainage |

## Use it when

- The user asks how soil water changed or will change

## Do not use it when

- The user only wants today's decision

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `field` | object | no | See `schemas/field.schema.json`. Use this or `fieldToken` |
| `fieldToken` | string | no | Private token. Use this or `field` |
| `records` | array | no | Up to 120 confirmed records, see `schemas/record.schema.json` |

The schema marks neither `field` nor `fieldToken` as required, but the tool needs one of them.

## Returns

Crop use, rain, runoff, irrigation, drainage, depletion and stress per day.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "field": {
    "location": {
      "lat": 60.81,
      "lon": 23.49
    },
    "crop": "potato",
    "plantingDate": "2026-05-20",
    "irrigation": {
      "system": "drip",
      "applicationRate": {
        "value": 3,
        "unit": "mm/h"
      }
    }
  },
  "records": [
    {
      "kind": "wetted",
      "date": "2026-07-11"
    }
  ]
}
```

## Often followed by

- `optimize_irrigation_schedule`
