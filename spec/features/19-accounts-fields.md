# Accounts and saved fields

Keep field setups and records between visits.

| | |
|---|---|
| Route | `/fields` |
| Evidence | Sign-in page seen live; the rest inferred |
| In the starter | Specification only |

## Interface

- Sign in and create account with email and password (10 characters or more)
- Field list, add field, open, edit, delete
- Claim a field that was set up in the chat
- Export my data, sign out, delete account

## Behaviour and rules

- The site states that it stores a password hash, not the password
- Deleting the account removes fields and records

## API

- `/api/auth/register, login, logout, me, export, account`
- `/api/fields, /api/fields/{id}, /events, /claim, /chat-token`

## Starter components (web/src)

- `pages/Fields (placeholder)`

## Done when

- One user can never read another user's field
- Use a maintained authentication library
