# Finnish crop guidance

Gives reference knowledge for one Finnish field crop: zone suitability, sowing and harvest windows, pests and diseases to watch in the month, rules active on the date and real Finnish cases. Every item names its sources.

| | |
|---|---|
| Name on the reference site | none (new for Finland) |
| Suggested name for ours | `get_crop_guidance` |
| Group | Look up |
| Changes data | No |
| Starter code | Built: `agent/tools/crop_knowledge.py`, data in `engine/fieldwater/data/finland/` |

## Use it when

- The grower asks when to sow or harvest, which crop suits their area, or what to watch for this month
- The grower asks which rules apply now (manure ban, winter cover, subsidy deadline)

## Do not use it when

- The question needs today's weather: use `check_frost_and_season` or `get_field_environment`
- The grower asks for a product or dose: the knowledge base never names doses; point to the Tukes register

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `crop` | string | yes | `spring_barley`, `oats`, `spring_wheat`, `winter_wheat`, `winter_rye`, `spring_turnip_rape`, `spring_rapeseed`, `potato`, `grass_silage` |
| `zone` | string | one of zone or lat | Finnish growing zone `I` to `VI` |
| `lat` | number | one of zone or lat | 59.5 to 70.2; guesses the zone and adds a warning |
| `on` | date | no | Default today |

## Returns

`crop`, `calendar` (sow and harvest windows, `suited`), `pests`, `activeRules`, `cases` and `sources` (id, title, url, status).

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md).

## Example input

```json
{
  "crop": "spring_barley",
  "zone": "II",
  "on": "2026-06-20"
}
```

## Often followed by

- `check_frost_and_season`
- `check_fertiliser_plan`
