# Explorer: Soil tab

Show the mapped soil and how much water it holds.

| | |
|---|---|
| Route | `/explore?tab=soil` |
| Evidence | Seen live |
| In the starter | Built for points; boundary averaging is not built |

## Interface

- Map unit: symbol, name, survey area and version
- Facts: drainage class, hydrologic group, storage 0 to 100 cm, shallowest water table, flooding
- Component table: name, share, drainage, group, slope, profile button
- Horizon drawing with depth scale, texture colours, bedrock hatch and root-zone line
- Horizon table: depths, texture, sand, silt, clay, organic matter, pH, bulk density, Ksat, available water
- Root-zone water with low, representative and high values

## Behaviour and rules

- Choosing another component redraws the profile
- Root zone stops at a restrictive layer
- With a boundary, map units are listed by area share
- Missing values show n/a

## API

- `GET /api/explorer/soil`
- `POST /api/explorer/soil`

## Starter components (web/src)

- `explorer/SoilTab`
- `explorer/HorizonProfile`

## Done when

- Null horizons such as bedrock never show as zero
