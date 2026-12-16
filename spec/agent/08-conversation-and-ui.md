# Conversation and interface

**Evidence:** Reference site for the endpoints, progress labels, suggested questions and panel. Polling is inferred. Our design for the event format.

## Endpoints seen

| Path | Likely use |
|---|---|
| `/api/chat/conversations` | Start a conversation |
| `/api/chat/conversations/{id}/messages` | Send a message |
| `/api/chat/conversations/{id}/turns/{turnId}` | Read the state of an answer |
| `/api/fields/{id}/chat-token` | Link a saved field to the chat |
| `/api/fields/claim` | Move a chat field into an account |

The page code showed no streaming reader in its main file, so it probably asks for the turn repeatedly.

## Turn response for ours

```json
{
  "id": "turn_01",
  "state": "working",
  "steps": [{"tool": "generate_irrigation_advice", "label": "Running the water balance", "state": "done"}],
  "answer": null,
  "figures": [],
  "receiptId": null
}
```

Poll about once a second while the state is `working`, and slow down after 10 seconds.

## Progress labels

| Tool | Our label |
|---|---|
| Location | Finding the place |
| Overview or soil | Reading the field |
| Weather | Checking the forecast |
| Advice | Running the water balance |
| What-if or uncertainty | Testing possible futures |
| Receipt | Opening the receipt |

Progress should name real steps, never invented ones.

## Panel

- Floating button, side panel, close and new-chat buttons
- Suggested questions in an empty chat
- Collapsed list of steps with the time taken
- Figures drawn from `data` by the page, never drawn by the AI
- Figures to support: root zone, what-if comparison, soil layers, forecast, groundwater, forecast lows
- Retry for an interrupted answer
- A permanent note that this is AI and decisions need checking

The starter panel is `web/src/components/chat/ChatPanel.tsx`. Replace its `send` function first.
