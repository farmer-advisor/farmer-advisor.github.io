# Soil profile

Returns mapped soil for a point or a field boundary.

| | |
|---|---|
| Name on the reference site | `get_field_soil_profile` |
| Suggested name for ours | `get_field_soil_profile` |
| Group | Look up |
| Changes data | No |
| Starter code | `GET /api/explorer/soil`; boundary input is not built |

## Use it when

- The user asks about soil, drainage or water holding

## Do not use it when

- The user wants a soil measurement; this is a map estimate

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | no | -90 to 90 |
| `lon` | number | no | -180 to 180, negative west |
| `boundary` | GeoJSON Polygon | no | 1 to 5 rings, 4 to 500 points each. Use this or a point |

## Returns

Map units, soil shares, texture by depth, available water range, drainage, restrictive layers, root-zone water.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49
}
```

## Often followed by

- `generate_irrigation_advice`
