# Multi-day plan

Plans irrigation over the forecast.

| | |
|---|---|
| Name on the reference site | `optimize_irrigation_schedule` |
| Suggested name for ours | `optimize_irrigation_schedule` |
| Group | Decide |
| Changes data | No |
| Starter code | `planner.plan`; the comparison is not built |

## Use it when

- The user asks about the week

## Do not use it when

- The user asks only about today

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `field` | object | no | See `schemas/field.schema.json`. Use this or `fieldToken` |
| `fieldToken` | string | no | Private token. Use this or `field` |
| `records` | array | no | Up to 120 confirmed records, see `schemas/record.schema.json` |
| `horizonDays` | integer | no | 3 to 7, default 7 |

The schema marks neither `field` nor `fieldToken` as required, but the tool needs one of them.

## Returns

Plan within system limits, compared with fixed-interval, threshold and checkbook schedules.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "field": {
    "location": {
      "lat": 28.1,
      "lon": -81.7
    },
    "crop": "snap_bean",
    "plantingDate": "2026-11-01",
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
      "date": "2026-12-11"
    }
  ],
  "horizonDays": 7
}
```

## Often followed by

- `run_uncertainty_analysis`
