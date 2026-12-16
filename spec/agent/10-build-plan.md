# Build plan

**Evidence:** Our design.

Stages 1 and 2 are built in `agent/`. Saved fields do not exist yet, so the built tools take `field` and not `fieldToken`.

| Stage | Build | Done when |
|---|---|---|
| 1. Contract (built) | `ToolResult`, registry, input checks | All six keys are returned for success and failure |
| 2. First five tools (built) | Location, overview, advice, what-if, receipt | Each works from a test without an AI |
| 3. Loop | Agent with limits and the answer check | A scripted AI passes every loop test |
| 4. Chat | Conversation endpoints, progress, figures | An interrupted answer can be retried |
| 5. Behaviour | Instructions tuned on the test cases | Safety cases all pass |
| 6. Memory | Fields, tokens, records | One visitor cannot open another's field |
| 7. Outside agents | MCP server on the same registry | The same input gives the same result as the chat |
| 8. Remaining tools | Simulation, uncertainty, weather, wells, accuracy | Each has its own test |
| 9. Alerts | Subscription, sending, stop link | Nothing is sent without consent |

## Suggested folders

```
agent/
  contract.py        ToolResult and error mapping
  registry.py        validation, permission, logging
  tools/             one file per tool
  loop.py            turn states and limits
  checks.py          number and unit check
  instructions.md    copied from prompts/
  model.py           the only file that knows the AI provider
  tests/
```

## Choices to make first

- [ ] Region, crops and languages
- [ ] AI provider and monthly budget
- [ ] Whether visitors need an account
- [ ] How long conversations are kept
- [ ] Who reviews advice before growers use it
