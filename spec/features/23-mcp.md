# Agent tools (MCP)

Give AI agents the same functions as the website.

| | |
|---|---|
| Route | `/mcp` |
| Evidence | Seen live |
| In the starter | Specification only |

## Interface

- 17 tools, listed in ../api/mcp-tools.json

## Behaviour and rules

- Stateless HTTP, POST only
- Listing is open; running a tool needs a bearer token
- Fields saved without an account expire 30 days after last use

## API

- `POST /mcp`

## Starter components (web/src)

- None

## Done when

- Tool results match the web API for the same input

## Full design

See [../agent/README.md](../agent/README.md) and [../agent/tools/index.md](../agent/tools/index.md).
