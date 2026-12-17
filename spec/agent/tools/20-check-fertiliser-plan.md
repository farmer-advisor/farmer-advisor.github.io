# Check a fertiliser plan

Checks one planned fertiliser or manure application against the Finnish Nitrates Decree (1250/2014): winter ban, frozen or saturated ground, water buffers, nitrogen caps and the autumn limit.

| | |
|---|---|
| Name on the reference site | none (new for Finland) |
| Suggested name for ours | `check_fertiliser_plan` |
| Group | Decide |
| Changes data | No |
| Starter code | Built: `agent/tools/crop_knowledge.py`, rules in `engine/fieldwater/data/finland/regulations.json` |

## Use it when

- The grower plans to spread manure, slurry or fertiliser and asks if it is allowed or how much

## Do not use it when

- The question is about plant protection products: the tool refuses; follow the label and Tukes authorisation

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `kind` | string | yes | `manure`, `organic_fertiliser` or `mineral_fertiliser` |
| `on` | date | yes | Planned date |
| `crop` | string | yes | Crop id as in `get_crop_guidance` |
| `solubleNKgHa` | number | yes | Soluble N for the year including this application |
| `soil` | string | no | `mineral_soil` (default) or `organic_soil` |
| `manureTotalNKgHa` | number | no | Total N from manure this year |
| `ground` | list | no | `snow_cover`, `frozen_soil`, `saturated_soil` |
| `distanceToWaterM` | number | no | Distance to the nearest water body |

## Returns

`allowed`, `problems` (rule id, message, legal reference), `notes` and `sources`. A breach is still status `ok` with `allowed: false`.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md).

## Example input

```json
{
  "kind": "manure",
  "on": "2027-05-10",
  "crop": "spring_barley",
  "solubleNKgHa": 90,
  "manureTotalNKgHa": 120
}
```

## Often followed by

- `log_field_record`
