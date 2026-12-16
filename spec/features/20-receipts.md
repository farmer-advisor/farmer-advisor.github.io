# Receipts

Let anyone check how a result was made.

| | |
|---|---|
| Route | `/receipts/{id}` |
| Evidence | Inferred from interface labels and the API schema |
| In the starter | Built, in-memory storage |

## Interface

- Inputs, result, sources with retrieval times, methods, engine version, hash
- Copy link, raw JSON

## Behaviour and rules

- SHA-256 over canonical JSON
- A mismatch shows a strong warning
- Receipts of saved fields open only for the owner

## API

- `GET /api/receipts/{id}`

## Starter components (web/src)

- `pages/Receipt`

## Done when

- Changing any stored value fails the check
