# Memory and tokens

**Evidence:** Reference site for token format, 30-day expiry and browser drafts. The meaning of the last two token parts is inferred. Our design for retention and storage.

| Memory | Holds | Lifetime |
|---|---|---|
| Turn | Tool results being used now | Until the turn ends |
| Conversation | Messages and steps | Our choice; suggest 30 days without an account |
| Field | Confirmed setup and records | Without an account, 30 days after last use on the reference site |
| Receipt | Sealed result | Our choice; must outlive the conversation |
| Browser | Units, theme, setup draft | Until the user clears it |

## Field token

The reference format is `fct.<field id>.<read or write>.<number>.<40 hex characters>`.

| Part | Meaning |
|---|---|
| Field id | Which field |
| Read or write | What the holder may do |
| Number | Probably an expiry or issue time (inferred) |
| 40 hex characters | Probably a signature (inferred) |

## Rules for ours

1. Sign tokens on the server with a secret key and compare signatures in constant time.
2. Include an expiry. Issue a read token unless writing is needed.
3. Keep tokens out of visible messages, logs, links and receipts.
4. Let the server attach the token to tool calls. The AI only needs to know that a field is loaded.
5. When a user signs in, let them claim a field from the chat and cancel the old token.
6. Deleting an account deletes its fields, records and conversations.

## What not to remember

Do not keep guesses, recommended irrigation as a record, or contact details outside the alert subscription.
