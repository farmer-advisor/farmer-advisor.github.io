# Explorer: Groundwater tab

Give regional groundwater context.

| | |
|---|---|
| Route | `/explore?tab=groundwater` |
| Evidence | Seen live |
| In the starter | Built, without monthly medians |

## Interface

- Radius: 10, 25 or 50 km
- Warning that a well is not the field's water table
- Well cards: name, distance, aquifer, depth, latest level, 30-day change, long-term trend
- Two-year depth chart with monthly median

## Behaviour and rules

- Depth axis is inverted
- API default radius is 15 km; the interface starts at 25 km
- Trend: Theil-Sen slope of annual medians with a Mann-Kendall p value
- Recent readings are marked provisional

## API

- `GET /api/explorer/groundwater?radiusKm=`

## Starter components (web/src)

- `explorer/GroundwaterTab`

## Done when

- Gaps in the record stay as gaps
