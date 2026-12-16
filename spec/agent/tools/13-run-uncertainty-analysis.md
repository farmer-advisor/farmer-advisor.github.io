# Uncertainty

Tests the plan against many possible futures.

| | |
|---|---|
| Name on the reference site | `run_uncertainty_analysis` |
| Suggested name for ours | `run_uncertainty_analysis` |
| Group | Decide |
| Changes data | No |
| Starter code | `ensemble.run` and `ensemble.drivers` |

## Use it when

- The user asks how sure the result is, or what if the forecast is wrong

## Do not use it when

- The range would be presented as a calibrated probability

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `field` | object | no | See `schemas/field.schema.json`. Use this or `fieldToken` |
| `fieldToken` | string | no | Private token. Use this or `field` |
| `records` | array | no | Up to 120 confirmed records, see `schemas/record.schema.json` |
| `members` | integer | no | 100 to 2,000, default 500 |
| `seed` | integer | no | 0 to 2,147,483,647 |

The schema marks neither `field` nor `fieldToken` as required, but the tool needs one of them.

## Returns

Depletion range by day, share of runs with stress, irrigation range, most important input.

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
  "members": 500,
  "seed": 1
}
```

## Often followed by

- `compare_irrigation_scenarios`
