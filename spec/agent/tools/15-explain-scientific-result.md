# Explain a receipt

Shows how a saved result was made.

| | |
|---|---|
| Name on the reference site | `explain_scientific_result` |
| Suggested name for ours | `explain_scientific_result` |
| Group | Explain |
| Changes data | No |
| Starter code | Built: `agent/tools/receipt.py` |

## Use it when

- The user asks why, or where a number came from

## Do not use it when

- There is no receipt yet

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `receiptId` | string | yes | `rcpt_` then lowercase letters and digits |

## Returns

Methods, inputs, sources with times, assumptions, versions, limits, seal check.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "receiptId": "rcpt_0a1b2c"
}
```

## Often followed by

- None
