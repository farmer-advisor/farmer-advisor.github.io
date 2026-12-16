# Explorer: Summary tab

Answer the main questions about a point at a glance.

| | |
|---|---|
| Route | `/explore?tab=summary` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Place name, coordinates, save, copy, ask and export buttons
- Cards: dominant soil, root-zone water, 30-day rain, 30-day ET, 7-day rain, drought, rain against normal, nearest well
- Small bar or line chart in rain, ET, forecast and drought cards

## Behaviour and rules

- Each card opens its tab
- Each card shows its kind of number
- Cards appear as their section loads; one failure does not block others

## API

- `GET /api/explorer/summary and all section endpoints`

## Starter components (web/src)

- `explorer/SummaryTab`
- `common/StatCard`
- `common/KindBadge`

## Done when

- A failed provider leaves the other cards usable
