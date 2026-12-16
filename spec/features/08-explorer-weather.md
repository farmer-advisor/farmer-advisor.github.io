# Explorer: Weather tab

Compare recent rain with crop water demand.

| | |
|---|---|
| Route | `/explore?tab=weather` |
| Evidence | Seen live |
| In the starter | Built, without custom period and station choice |

## Interface

- Period: 7, 30, 90 days or custom
- Station menu with distance and good, fair or poor match
- Latest observation: temperature, humidity, wind, solar, rain today, soil temperature
- Totals: gauge rain, radar rain, two ET methods, days with data
- Charts: daily rain, high and low temperature, daily ET, cumulative rain against ET
- Daily table and nearby station list

## Behaviour and rules

- Period limit is 366 days and cannot end in the future
- Missing days are gaps, never zero
- Gauge rain belongs to the station; radar rain belongs to the point
- Each chart has a table view, notes and downloads

## API

- `GET /api/explorer/weather?start=&end=&station=`

## Starter components (web/src)

- `explorer/WeatherTab`
- `charts/ChartCard`

## Done when

- Totals state how many days had data
