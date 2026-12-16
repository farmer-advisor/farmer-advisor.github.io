# Forecast and alerts

Show the week ahead.

| | |
|---|---|
| Route | `/explore?tab=weather` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Seven day cards: high, low, rain chance, expected rain, forecast ET
- Active weather alerts or a clear message
- Forecast office and issue time

## Behaviour and rules

- Response also includes hourly temperature and humidity
- Temperature, rain and ET follow the unit switch

## API

- `GET /api/explorer/forecast`

## Starter components (web/src)

- `explorer/ForecastStrip`

## Done when

- Issue time is always visible
