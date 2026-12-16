# Freeze alerts

Warn growers about cold nights.

| | |
|---|---|
| Route | `Through chat` |
| Evidence | Read from the published tool description |
| In the starter | Specification only |

## Interface

- Text or email for one point until April 30

## Behaviour and rules

- Triggers: forecast low of 34 F or lower in the next 3 mornings, or an official frost or freeze notice
- One follow-up if the threat grows
- Needs explicit consent and a confirmed contact
- The site currently runs this in test mode

## API

- `MCP tool subscribe_freeze_alert`

## Starter components (web/src)

- None

## Done when

- Every message has a way to stop
