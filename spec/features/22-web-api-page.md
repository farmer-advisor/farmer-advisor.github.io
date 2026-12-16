# Developer API page

Document the public API.

| | |
|---|---|
| Route | `/web-api` |
| Evidence | Seen live |
| In the starter | Specification only; FastAPI serves its own page at /docs |

## Interface

- Example request and response
- Endpoints generated from the OpenAPI file, each with a live request form
- Agent setup, rate limits, error format, terms

## Behaviour and rules

- 120 requests a minute; 20 for model runs
- Errors are {error, message}

## API

- `GET /api/openapi.json`

## Starter components (web/src)

- None

## Done when

- The list always matches the running server
