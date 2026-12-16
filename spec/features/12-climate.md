# Explorer: Climate tab

Compare this year's rain with normal.

| | |
|---|---|
| Route | `/explore?tab=climate` |
| Evidence | Seen live |
| In the starter | Built, without annual totals |

## Interface

- Year to date, normal to date, percent of normal
- Monthly chart: this year, last year, normal
- Annual chart with partial years marked

## Behaviour and rules

- Normal period is 1991 to 2020
- Future months are blank

## API

- `GET /api/explorer/climate`

## Starter components (web/src)

- `explorer/ClimateTab`

## Done when

- A partial year is never drawn as complete
