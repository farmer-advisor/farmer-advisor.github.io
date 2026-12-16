# App shell

Shared frame: navigation, unit system, theme and footer.

| | |
|---|---|
| Route | `All pages` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Sticky 56 px header: logo, five links (Explorer, Irrigation Advisor, Fields, Methods, API)
- US or Metric switch, theme button, account link
- Mobile menu with the same links and controls
- Footer with disclaimer, links and build number
- Skip-to-content link

## Behaviour and rules

- Active link has a 2 px accent underline
- Theme cycles through light, dark and system
- Units and theme persist in the browser (`units`, `theme`)
- Switching units converts display only; stored values stay metric
- Page-level error screen with reload

## API

- `GET /api/app-info`

## Starter components (web/src)

- `layout/AppShell`
- `common/Segmented`

## Done when

- Reload keeps units and theme
- All controls work by keyboard
