# Log a confirmed record

Stores something that happened in the field.

| | |
|---|---|
| Name on the reference site | `log_field_record` |
| Suggested name for ours | `log_field_record` |
| Group | Remember |
| Changes data | Yes, confirm with the user first |
| Starter code | Validation exists in `domain.FieldEvent`; storage is not built |

## Use it when

- The grower says they irrigated, read a gauge, took a soil reading or saw the soil fully wet

## Do not use it when

- The irrigation is only recommended or planned

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `fieldToken` | string | yes | Private token of the saved field |
| `record` | object | yes | One record, see `schemas/record.schema.json` |
| `confirmedByGrower` | boolean | yes | Must be `true` |

## Returns

The stored record.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "fieldToken": "fct.example",
  "record": {
    "kind": "irrigation",
    "date": "2026-12-14",
    "depth": {
      "value": 0.5,
      "unit": "in"
    }
  },
  "confirmedByGrower": true
}
```

## Often followed by

- `generate_irrigation_advice`
