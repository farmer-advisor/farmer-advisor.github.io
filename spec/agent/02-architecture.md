# Architecture

**Evidence:** Reference site for the shared tools, MCP server and chat endpoints. Our design for the split into services.

![Architecture](diagrams/architecture.svg)

| Part | Job | Must not |
|---|---|---|
| Chat panel | Show messages, progress, figures | Hold secrets or calculate |
| Conversation service | Store turns, start the agent, report progress | Decide anything about irrigation |
| Agent | Choose tools, ask questions, write the answer | Invent numbers or call data providers directly |
| Tool registry | Validate input, check permission, run the tool, shape the result | Contain prompts |
| Engine and explorer services | Calculate and fetch | Know that an AI exists |
| Receipt store | Keep sealed results | Change them |

## Two ways in, one tool layer

1. **Built-in chat:** the agent calls the registry directly.
2. **Outside agents:** an MCP server exposes the same registry. On the reference site it uses stateless HTTP with POST only. Listing tools is open, and running one needs a bearer token.

Because both use the same registry, a fix in one tool reaches both.

## Dependencies point one way

Chat panel → conversation service → agent → tool registry → services. You can test the registry without an AI and replace the AI model without touching the engine.
