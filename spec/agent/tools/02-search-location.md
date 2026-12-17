# Find a location

Turns a Finnish place name, village or address into coordinates.

| | |
|---|---|
| Name on the reference site | `search_location` |
| Suggested name for ours | `search_location` |
| Group | Look up |
| Changes data | No |
| Starter code | Built: `agent/tools/location.py` |

## Use it when

- The user names a place

## Do not use it when

- The user already gave coordinates

## Inputs

| Input | Type | Required | Rule |
|---|---|---|---|
| `query` | string | yes | 2 to 200 characters, as the user wrote it |

## Returns

Up to five candidates. Places outside the region are not returned.

The result uses the shared format in [../03-tool-contract.md](../03-tool-contract.md). The exact keys inside `data` are not published.

## Example input

```json
{
  "query": "Seinäjoki"
}
```

## Often followed by

- `get_field_environment`
