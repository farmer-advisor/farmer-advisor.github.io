# Advisor: what-if scenarios

Compare one change with today's plan.

| | |
|---|---|
| Route | `/advisor` |
| Evidence | Inferred from interface labels and the API schema |
| In the starter | Built, with three preset scenarios |

## Interface

- Delay 1 to 6 days
- Apply less: factor 0 to 2
- Heavy rain on day 0 to 6
- Ignore forecast rain
- Switch system

## Behaviour and rules

- Up to 6 scenarios
- All use the same simulated weather
- Reports water applied and saved, stress days, lowest Ks and drainage
- Never reports yield

## API

- `POST /api/advisor/scenarios`

## Starter components (web/src)

- `advisor/ScenarioPanel`

## Done when

- A scenario equal to the baseline gives identical results
