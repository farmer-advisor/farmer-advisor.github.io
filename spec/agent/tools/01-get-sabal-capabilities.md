# Capabilities and limits

States what the system supports and what it will refuse.

| | |
|---|---|
| Name on the reference site | `get_sabal_capabilities` |
| Suggested name for ours | `get_capabilities` |
| Group | Look up |
| Changes data | No |
| Starter code | `GET /api/app-info`, extended with limits |

## Use it when

- The user asks what the assistant can do
- The crop or irrigation system is unfamiliar

## Do not use it when

- The answer is already in this conversation

## Inputs

This tool takes no input.

## Returns

Coverage, crops, systems, data source behind each tool, refusals.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{}
```

## Often followed by

- `search_location`
