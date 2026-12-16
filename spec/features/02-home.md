# Home

Explain the product and send visitors to one of the two tools.

| | |
|---|---|
| Route | `/` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Headline, one-sentence description and search box
- Example field link and setup link
- Region map drawn as SVG with latitude lines and station dots
- Four-part sky, crop, root zone and groundwater cross-section
- Two tool links
- Sample receipt
- Four stated limits
- Public data credits

## Behaviour and rules

- Choosing a search result opens the Explorer at that point
- Station dots fade in; motion stops when reduced motion is requested

## API

- `GET /api/geocode`
- `GET /api/stations`

## Starter components (web/src)

- `pages/Home`
- `search/LocationSearch`

## Done when

- Search result opens /explore with lat and lon
