# Frost and season check

Gives the effective temperature sum since 1 January and the forecast nights with frost risk for a point in Finland.

| | |
|---|---|
| Name on the reference site | none (new for Finland; the reference site had a freeze alert subscription instead) |
| Suggested name for ours | `check_frost_and_season` |
| Group | Look up |
| Changes data | No |
| Starter code | Built: `agent/tools/season.py` |

## Use it when

- The grower asks about night frost, frost protection or how far the season has come
- The grower asks when to sow, or whether the crop has had enough warmth

## Do not use it when

- The question is about irrigation amounts: use `generate_irrigation_advice`

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | yes | Decimal degrees |
| `lon` | number | yes | Decimal degrees, east positive |
| `crop` | string | no | One of the supported crops; sets the damage temperature |

## Returns

`effectiveTemperatureSumDegC`, `thermalGrowingSeasonStart` and `frostNights` (date, forecast low, level: damaging, likely or possible), most serious first.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md).

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49,
  "crop": "strawberry"
}
```

## Often followed by

- `generate_irrigation_advice`
