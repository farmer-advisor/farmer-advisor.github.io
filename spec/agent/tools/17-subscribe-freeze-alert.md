# Turn on freeze alerts

Subscribes a contact to cold-night alerts for one point.

| | |
|---|---|
| Name on the reference site | `subscribe_freeze_alert` |
| Suggested name for ours | `subscribe_freeze_alert` |
| Group | Act |
| Changes data | Yes, confirm with the user first |
| Starter code | Not built. Needs a message provider and a stop link |

## Use it when

- The user said yes, gave a contact and confirmed it when read back

## Do not use it when

- Any of those three steps is missing

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `lat` | number | yes | -90 to 90 |
| `lon` | number | yes | -180 to 180, negative west |
| `label` | string | no | 1 to 40 characters |
| `phone` | string | no | 7 to 24 characters, US mobile. Phone or email is needed |
| `email` | string | no | 3 to 254 characters |
| `firstName` | string | no | 1 to 40 characters, only if offered |
| `consent` | boolean | yes | `true` only after the user agrees |

## Returns

Masked contact, frost outlook, test-mode notice. Active until April 30.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "lat": 60.81,
  "lon": 23.49,
  "label": "North block",
  "email": "grower@example.com",
  "consent": true
}
```

## Often followed by

- None
