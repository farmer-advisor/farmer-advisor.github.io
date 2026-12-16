# Explorer: Sources tab

List every retrieval behind the panel.

| | |
|---|---|
| Route | `/explore?tab=sources` |
| Evidence | Seen live |
| In the starter | Built |

## Interface

- Grouped by section: dataset, URL, retrieval time, cache age, period, licence, attribution, hash, notes

## Behaviour and rules

- Notes record unit conversions and known caveats
- Links open in a new tab

## API

- `provenance in every section response`

## Starter components (web/src)

- `explorer/SourcesTab`

## Done when

- Every section contributes at least one source
