# Today's irrigation decision

Says whether to irrigate today, how much and for how long.

| | |
|---|---|
| Name on the reference site | `generate_irrigation_advice` |
| Suggested name for ours | `generate_irrigation_advice` |
| Group | Decide |
| Changes data | No |
| Starter code | Built: `agent/tools/advice.py` |

## Use it when

- The user asks whether, how much or how long to irrigate today

## Do not use it when

- Crop or system is unsupported
- The user wants history; use the simulation

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `field` | object | no | See `schemas/field.schema.json`. Use this or `fieldToken` |
| `fieldToken` | string | no | Private token. Use this or `field` |
| `records` | array | no | Up to 120 confirmed records, see `schemas/record.schema.json` |

The schema marks neither `field` nor `fieldToken` as required, but the tool needs one of them.

## Returns

Decision, root-zone status, forecast used, multi-day plan, uncertainty, receipt. Returns `needs_input` if the soil-water state is unknown.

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

- `compare_irrigation_scenarios`
- `explain_scientific_result`
