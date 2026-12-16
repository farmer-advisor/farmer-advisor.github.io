# Advisor: five-step setup

Collect what the water balance needs.

| | |
|---|---|
| Route | `/advisor` |
| Evidence | Step 1 seen live; steps 2 to 5 inferred |
| In the starter | Built, without map, boundary, station choice and wetted percent |

## Interface

- Step 1: point or boundary, name, area (acres or ha), station, water table, measured available water, root depth
- Step 2: crop, planting date, expected end date
- Step 3: system, rate, efficiency, hours per day, shortest event, blocked weekdays, mulch, wetted percent
- Step 4: field records
- Step 5: review with edit links and missing inputs
- Side panel: station and soil found for the point

## Behaviour and rules

- Draft persists in the browser; Start over clears it
- Limits: efficiency 30 to 100, hours above 0 to 24, shortest event 0 to 720 minutes, wetted 5 to 100
- Unsupported systems are explained before the last step

## API

- `GET /api/app-info`
- `POST /api/advisor/check`

## Starter components (web/src)

- `advisor/SetupWizard`
- `advisor/RecordsEditor`

## Done when

- Reload keeps the draft
- Errors sit next to their field
