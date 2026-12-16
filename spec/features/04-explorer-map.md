# Explorer map

Choose a point or draw a field.

| | |
|---|---|
| Route | `/explore` |
| Evidence | Seen live |
| In the starter | Built, without saved-location markers |

## Interface

- Full-height map beside a detail panel; stacked below 900 px
- Zoom, layers, satellite, draw boundary, my location, map centre
- Pin for the chosen point, station markers, well markers
- Scale bar, attribution and active-layer legend

## Behaviour and rules

- Click or tap selects a point
- Keyboard: arrows pan, plus and minus zoom, Enter selects the centre
- Point and open tab live in the URL: lat, lon, tab
- A drawn boundary replaces point soil with area-weighted soil
- Rejects points outside the region and boundaries larger than one field
- Handles denied or failed geolocation
- Falls back to imagery when the street map fails

## API

- `GET /api/explorer/location`
- `POST /api/explorer/soil`

## Starter components (web/src)

- `map/MapView`
- `pages/Explorer`

## Done when

- Opening a copied URL restores point and tab
- Map click works with every layer visible
