# Past accuracy

Reports how earlier forecasts compared with sensors.

| | |
|---|---|
| Name on the reference site | `get_validation_performance` |
| Suggested name for ours | `get_validation_performance` |
| Group | Explain |
| Changes data | No |
| Starter code | Not built. See `../features/21-methods-checkplot.md` |

## Use it when

- The user asks whether the system can be trusted

## Do not use it when

- The result would be applied to an irrigated field; checks use grass sites

## Inputs

This tool takes no input.

## Returns

Skill by site and lead time, against assuming no change.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{}
```

## Often followed by

- None
