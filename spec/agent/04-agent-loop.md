# Agent loop

**Evidence:** Reference site for turns, progress messages and status rules. Our design for the limits and the state table.

![One turn](diagrams/agent-loop.svg)

## Steps in one turn

1. Store the question and open a turn.
2. Send the instructions, recent messages, known location, known field and tool list to the AI.
3. The AI answers, asks a question or requests a tool.
4. The registry checks the input and permission, then runs the tool.
5. Add the result to the turn and go back to step 3.
6. Check the draft answer, then store it and close the turn.

## Turn states

| State | Enters when | Leaves to |
|---|---|---|
| Working | A question arrives | Any state below |
| Waiting for user | A detail or confirmation is needed | Working, on reply |
| Answered | The answer passed its checks | End |
| Declined | The request is out of scope | End |
| Failed | A limit, timeout or repeated error | Working, on retry |

## Suggested starting limits

| Limit | Value | Reason |
|---|---|---|
| Tool calls per turn | 8 | Stops loops |
| Same tool with the same input | 1, plus one retry after `error` | Stops repeats |
| Decision tools per minute per client | 20 | Matches the reference rate limit for model runs |
| Read-only calls at once | 3 | Faster without flooding providers |
| Calls that change data at once | 1 | Keeps confirmation clear |

These values are starting points. Adjust them from your logs.

## Check before answering

- Every number appears in a tool result from this conversation.
- Units match the result, or were converted by code.
- Forecast and modeled values are named as such.
- A decision links to its receipt.
- If the check fails, rewrite once. If it fails again, show the tool's `summary`.
