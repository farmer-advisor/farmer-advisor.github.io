# Methods and forecast checking

Explain the science and report accuracy.

| | |
|---|---|
| Route | `/methods` |
| Evidence | Seen live |
| In the starter | Short methods page built; forecast checking is specification only |

## Interface

- Number kinds, models with citations, sources, limits, privacy
- Skill table: site, lead 1 to 7 days, n, MAE, RMSE, bias, skill against persistence, period

## Behaviour and rules

- Checks soil water (0 to 30 cm, m3/m3) against public sensors
- Shows n/a below 30 verified forecasts
- Reference sites are grass, not irrigated fields

## API

- `GET /api/checkplot/summary`

## Starter components (web/src)

- `pages/Methods`

## Done when

- Skill = 1 - error / persistence error; negative means worse than persistence
