# Map layers

Show agency map layers above the base map.

| | |
|---|---|
| Route | `/explore` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Panel grouped by Basemap, Points, Soil, Weather, Regulatory and Hazard
- Checkbox, opacity slider, description, caveat and source per layer
- Drought legend D0 to D4

## Behaviour and rules

- Layers load only from their minimum zoom
- Shows a warning if tiles fail
- Definitions come from the server, see ../api/map-layers.json

## API

- `GET /api/layers`
- `GET /api/stations.geojson`

## Starter components (web/src)

- `map/LayerPanel`
- `map/MapView`

## Done when

- Each visible layer shows its credit
