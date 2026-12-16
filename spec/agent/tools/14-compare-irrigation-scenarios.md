# What-if comparison

Compares one change with the recommended plan.

| | |
|---|---|
| Name on the reference site | `compare_irrigation_scenarios` |
| Suggested name for ours | `compare_irrigation_scenarios` |
| Group | Decide |
| Changes data | No |
| Starter code | Built: `agent/tools/scenarios.py` |

## Use it when

- The user asks "what if I wait, use less, or it rains?"

## Do not use it when

- The user asks about yield; only water stress is reported

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `field` | object | no | See `schemas/field.schema.json`. Use this or `fieldToken` |
| `fieldToken` | string | no | Private token. Use this or `field` |
| `records` | array | no | Up to 120 confirmed records, see `schemas/record.schema.json` |
| `scenarios` | array | yes | 1 to 6, see `schemas/scenario.schema.json` |

The schema marks neither `field` nor `fieldToken` as required, but the tool needs one of them.

## Returns

Water applied and saved, stress days, lowest stress coefficient, drainage. The recommended plan is always added.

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
  "scenarios": [
    {
      "kind": "delay",
      "days": 2,
      "label": "Wait two days"
    }
  ]
}
```

## Often followed by

- `explain_scientific_result`
