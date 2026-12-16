# Save the field setup

Stores a confirmed field so later questions can reuse it.

| | |
|---|---|
| Name on the reference site | `save_field_context` |
| Suggested name for ours | `save_field_context` |
| Group | Remember |
| Changes data | Yes, confirm with the user first |
| Starter code | Not built. Needs a fields table and token signing |

## Use it when

- The user confirmed the setup and will ask more questions

## Do not use it when

- The setup is still a guess
- The user wants a one-off answer

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `field` | object | no | See `schemas/field.schema.json`. Use this or `fieldToken` |
| `fieldToken` | string | no | Private token. Use this or `field` |

## Returns

A private field token. Send `field` to create, or both inputs to update.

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
  }
}
```

## Often followed by

- `generate_irrigation_advice`
- `log_field_record`
