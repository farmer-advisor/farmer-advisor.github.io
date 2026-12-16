# Explorer: Context tab

Show rules and hazards that apply at the point.

| | |
|---|---|
| Route | `/explore?tab=context` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Basin plan, springs protection and flood zone cards
- Drought bars: none, D0 to D4
- Weekly history of D1 or worse

## Behaviour and rules

- Drought categories are cumulative
- Wording gives context, never a compliance decision

## API

- `GET /api/explorer/context`

## Starter components (web/src)

- `explorer/ContextTab`

## Done when

- Drought map date is visible
