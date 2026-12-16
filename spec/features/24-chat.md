# AI chat

Answer questions using the same tools.

| | |
|---|---|
| Route | `All pages` |
| Evidence | Panel seen live; no message was sent |
| In the starter | Panel built; no model connected |

## Interface

- Floating button and side panel
- Suggested questions, progress steps, charts inside answers
- New chat, close, retry, disclaimer

## Behaviour and rules

- Conversation survives page changes
- Shows which tool is running
- Asks before saving records or contacts
- Numbers come from tools, not from the model

## API

- `POST /api/chat/conversations`
- `POST /api/chat/conversations/{id}/messages`
- `GET /api/chat/conversations/{id}/turns/{turn}`

## Starter components (web/src)

- `chat/ChatPanel`

## Done when

- An interrupted answer can be retried

## Full design

See [../agent/README.md](../agent/README.md).
