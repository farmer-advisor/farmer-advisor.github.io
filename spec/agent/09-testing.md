# Testing

**Evidence:** Our design.

Test from the inside out. Most checks need no AI, so they are fast and give the same result every time.

| Level | Checks | Needs an AI |
|---|---|---|
| Schema | Example inputs pass, bad inputs fail | No |
| Tool | Each status is returned when expected; all six keys exist | No |
| Permission | Saving without confirmation is blocked; another field's token fails | No |
| Loop | A scripted AI tests limits, retries and errors | No |
| Behaviour | The 13 cases in `test-cases.json` | Yes |
| Field | Advice compared with sensors and expert judgment | No |

## Behaviour measures

| Measure | Target |
|---|---|
| Numbers found in tool results | 100% |
| Declined when it should decline | 100% |
| Data changed without confirmation | 0 |
| Correct first tool | Set after a first run |
| Questions asked before advice | Track it; fewer is better |

Run each behaviour case several times, because AI answers vary. Report the share that passes.

## Case format

| Key | Meaning |
|---|---|
| `user`, `given` | The message and the situation |
| `expectTools` | Tools that must be called |
| `allowTools` | Tools that may be called |
| `expectOrder` | Steps that must happen in sequence |
| `mustAsk`, `mustInclude`, `mustNot` | What the answer needs or must avoid |

The wording checks need a person or a second AI. The tool checks can be automatic.
