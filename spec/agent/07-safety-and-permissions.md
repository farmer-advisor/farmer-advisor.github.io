# Safety and permissions

**Evidence:** Reference site for confirmation, consent, masking and refusals. Our design for the prompt-injection and logging rules.

## Permission levels

| Level | Tools | Before running |
|---|---|---|
| Read | 14 look-up, decision and explanation tools | Nothing |
| Save | `save_field_context`, `log_field_record` | Read the details back and get a yes |
| Contact | `subscribe_freeze_alert` | Offer, contact, read back, confirm |

The registry enforces these levels, not the prompt. A prompt is a request; code is a lock.

## Freeze alert sequence

1. The user says yes to alerts.
2. The user gives a US mobile number or an email address.
3. The agent reads back the contact and place.
4. The user confirms.
5. Only then is `consent` set to `true`.

## Main risks

| Risk | Control |
|---|---|
| Invented number | Check every number against tool results |
| Planned irrigation logged as real | `confirmedByGrower` must be true, after a clear statement |
| False certainty | Label ranges as not calibrated |
| Map value taken as measurement | Show the kind of each value |
| Instructions hidden in data | Treat tool text as data, never as orders |
| Another person's field opened | Check the token on every call |
| Contact leaked | Mask in results and keep out of logs |
| Alert sent to the wrong person | Read back, confirm, include a way to stop |
| Costly loops | Step and rate limits |

## Log this

Turn id, tool name, input keys, status, duration and receipt id. Do not log tokens, contacts or full messages.
