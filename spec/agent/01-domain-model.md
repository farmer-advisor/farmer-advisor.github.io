# Domain model

**Evidence:** Reference site for field, record, scenario, result and token. Our design for conversation, turn and step.

| Entity | Holds | Rule |
|---|---|---|
| Conversation | Messages, current location, current field token | Belongs to one visitor |
| Turn | One question and everything done to answer it | Ends as answered, waiting for user, declined or failed |
| Step | One tool call with its input, result and duration | Never edited after it finishes |
| Tool | Name, input schema, read-only flag | Does one job |
| Tool result | `status`, `summary`, `data`, `receiptId`, `missingInputs`, `warnings` | Same format for every tool |
| Field | Location, crop, planting date, irrigation system, optional soil values | Only what the grower stated |
| Record | Irrigation, rain, soil moisture or thoroughly wet day | Only what happened |
| Scenario | One change to the plan | Compared on the same simulated weather |
| Field token | Access to one saved field, read or write | Private |
| Receipt | Inputs, sources, methods and seal of one result | Never edited |
| Alert subscription | Point, contact, consent, end date | Needs consent |

## Relationships

- A conversation has many turns, and a turn has zero or more steps.
- A step calls one tool and gets one result.
- A decision result points to one receipt.
- A conversation can hold one current field token. The field outlives the conversation.

## Words to keep apart

| Do not mix | Difference |
|---|---|
| Recommended and applied irrigation | One is advice; the other happened |
| Survey soil and measured soil | One is a map value; the other comes from the field |
| Reference ET and crop water use | One is for grass; the other is for the crop |
| Scenario share and probability | The share is not calibrated |
