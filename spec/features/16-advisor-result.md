# Advisor: daily decision

Say what to do today and why.

| | |
|---|---|
| Route | `/advisor` |
| Evidence | Inferred from interface labels and the API schema |
| In the starter | Built, without schedule comparison |

## Interface

- Decision: irrigate, skip or monitor, with depth and run time
- Scope badge: operational or experimental
- Root-zone gauge with stress threshold
- Next 3 days of crop use and rain; next irrigation date
- 7-day schedule with blocked days
- 14-day depletion chart with 10th to 90th percentile range
- Daily share of scenarios with stress
- Which input matters most
- Comparison with fixed-interval, threshold and checkbook schedules

## Behaviour and rules

- Valid for today only
- Ranges are labelled as not calibrated
- Three outcomes: ok, needs_input, refused
- Recompute, edit setup, save field, log record, open receipt

## API

- `POST /api/advisor/recommend`

## Starter components (web/src)

- `advisor/DecisionCard`
- `advisor/RootZoneGauge`
- `advisor/ResultView`

## Done when

- No rate means no run time, with an explanation
- Unknown starting water never gives a decision
