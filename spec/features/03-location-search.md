# Location search

Find a place, address or ZIP code.

| | |
|---|---|
| Route | `Home, Explorer, Advisor` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Search input with icon and clear button
- Suggestion list
- Messages for no match and service failure

## Behaviour and rules

- Starts at 2 characters, maximum 200
- Result carries label, kind, lat, lon, county and source
- Combobox pattern: arrow keys, Enter, Escape
- Cancel the previous request when the text changes

## API

- `GET /api/geocode?q=`

## Starter components (web/src)

- `search/LocationSearch`

## Done when

- A slow old response never replaces a newer one
