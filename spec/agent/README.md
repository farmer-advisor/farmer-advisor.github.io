# Agent documentation

The agent is the AI assistant that answers questions and supports irrigation decisions. It chooses tools and explains results. The engine does the calculations.

Think of a restaurant: the AI is the waiter, the tools are the order form and the engine is the kitchen. The waiter never cooks.

![Architecture](diagrams/architecture.svg)

## Modules

| File | Answers | Read it if you build |
|---|---|---|
| [01-domain-model.md](01-domain-model.md) | What things does the agent handle? | Everything |
| [02-architecture.md](02-architecture.md) | Which parts are there and how do they connect? | Everything |
| [03-tool-contract.md](03-tool-contract.md) | What format does every tool use? | Tool server |
| [04-agent-loop.md](04-agent-loop.md) | What happens in one turn? | Agent |
| [05-decision-policy.md](05-decision-policy.md) | Which tool, which question, when to decline? | Agent |
| [06-memory-and-tokens.md](06-memory-and-tokens.md) | What is remembered and who can read it? | Storage |
| [07-safety-and-permissions.md](07-safety-and-permissions.md) | What must never happen? | Everything |
| [08-conversation-and-ui.md](08-conversation-and-ui.md) | How does the chat panel work? | Web interface |
| [09-testing.md](09-testing.md) | How do we know it works? | Tests |
| [10-build-plan.md](10-build-plan.md) | What do we build first? | Planning |
| [11-evidence.md](11-evidence.md) | What was seen and what was inferred? | Review |
| [tools/](tools/index.md) | What does each of the 17 tools do? | Tool server |
| [schemas/](schemas/) | What input is valid? | Code and tests |
| [prompts/assistant-instructions.md](prompts/assistant-instructions.md) | What do we tell our AI? | Agent |

## How to read the labels

Each module starts with an **Evidence** line. *Reference site* means it was read from Sabal's published tool list, API page or page code. *Our design* means it is a proposal for your version.

## Keeping it modular

One rule lives in one file. If a tool changes, edit its file and `schemas/tools.json`. If a behaviour changes, edit the module that owns it and add a case to `test-cases.json`.
