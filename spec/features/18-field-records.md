# Field records

Keep the water balance tied to what happened.

| | |
|---|---|
| Route | `/advisor and /fields` |
| Evidence | Inferred from interface labels and the API schema |
| In the starter | Built in the setup |

## Interface

- Irrigation: date with depth or run time
- Rain gauge: date and depth
- Soil moisture: date, volumetric percent 0 to 70, sensor depth
- Thoroughly wet: date only

## Behaviour and rules

- Only confirmed events, never planned ones
- Up to 200 per request
- Run time needs a system rate
- Saved records show their origin: user, chat or sensor

## API

- `POST and DELETE /api/fields/{id}/events`

## Starter components (web/src)

- `advisor/RecordsEditor`

## Done when

- Adding a record updates the decision
