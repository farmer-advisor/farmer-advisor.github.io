# Evidence

Read on December 15, 2026. No message was sent to the assistant, and no tool was run.

| Finding | Source | Confidence |
|---|---|---|
| 17 tools, inputs, limits and read-only marks | Tool list from the MCP server | Confirmed |
| Six result keys and the rules for `needs_input` and `refused` | MCP server instructions | Confirmed |
| Stateless POST, token needed to run tools | API page | Confirmed as stated |
| The chat uses the same tools | API page | Stated by the site |
| Alerts run in test mode | `/api/app-info` reports `dry_run` | Confirmed on that date |
| Conversations, messages and turns | Paths in the page code | Confirmed paths, inferred use |
| Progress labels and suggested questions | Text in the page code | Confirmed |
| Polling for answers | No streaming reader in the main page file | Inferred |
| Token expiry and signature | Shape of the token pattern | Inferred |
| Keys inside `data` | Not published | Unknown |
| AI model and provider | Not visible | Unknown |
| Full assistant instructions | Not visible | Unknown |
| Loop limits and server code | Not visible | Unknown |

## To learn more

Ask the UF/IFAS Water Resources Research lab. They can explain the model, limits and evaluation, and can issue a token for testing.
