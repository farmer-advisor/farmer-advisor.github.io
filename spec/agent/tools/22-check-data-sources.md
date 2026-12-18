# Data source status

Lists, for each kind of data, the sources in the order they are asked and whether each one works right now.

| | |
|---|---|
| Name on the reference site | none (new for Finland) |
| Suggested name for ours | `check_data_sources` |
| Group | Look up |
| Changes data | No |
| Starter code | Built: `agent/tools/data.py` |

## Use it when

- Data looks wrong, missing or marked as sample
- The grower asks where the data comes from

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `variable` | string | no | Only this kind of data |

## Returns

`chains`: per variable, each source's tier (national, european, sample), kind, readiness and the reason it is not ready (missing credentials, package or file), plus its state (ok, degraded, down, off, unknown).

## Example input

```json
{
  "variable": "weather.daily"
}
```
