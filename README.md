# Field advisor kit

A modular reference and starter for rebuilding the functions of Sabal Field Advisor. `spec/` records what the site does. The other folders hold original code you can build on.

The starter uses **synthetic sample data**. Do not use it for real irrigation decisions.

## Folders

| Folder | Holds |
|---|---|
| `spec/feature-index.md` | Start here: all 25 features with evidence and build status |
| `spec/features/` | One file per feature: interface, rules, API, components, acceptance checks |
| `spec/features.json` | The same inventory for scripts or AI tools |
| `spec/design/` | Measured colours, type and layout, plus a component inventory |
| `spec/api/` | Endpoints, request schema, response shapes, map layers, agent tools |
| `spec/agent/` | The AI agent, module by module: loop, tool contract, 17 tools, safety, tests and build plan |
| `spec/data/` | Data sources, terms and unit conversions |
| `spec/screenshots/` | Ten reference screens |
| `engine/` | Python water-balance engine and tests |
| `agent/` | Tool layer for the AI assistant: result format, registry and the first five tools, with tests |
| `api/` | FastAPI server with sample data and tests |
| `web/` | React and TypeScript interface |

## Run it

You need Python 3.11 or newer and Node 22 or newer. Run these from this folder.

```bash
pip install -r requirements.txt
PYTHONPATH=engine:api:. python -m pytest engine api agent
PYTHONPATH=engine:api:. python -m agent list
PYTHONPATH=engine:api:. python -m agent run search_location '{"query": "Grove"}'
PYTHONPATH=engine:api uvicorn main:app --reload --port 8000
```

In a second terminal:

```bash
cd web
npm install
npm run dev
```

Open the address that Vite prints. On Windows, use `;` instead of `:` in `PYTHONPATH`.

## Debugging

- API: set `FIELD_DEBUG=1` for debug logs and full error messages.
- Agent tools: `FIELD_DEBUG=1` logs tracebacks and shows the cause in error results. Normal logs hold input names, never values.
- Web: `npm run dev` logs every API call to the browser console and shows page errors on screen.
- API explorer: open `http://localhost:8000/docs`.

## Replace sample data with real data

Think of `api/sample_data.py` as a wall of sockets. Each function is one socket with a fixed shape, so you can plug in a real provider without changing the interface or the engine.

1. Choose your region and set `BOUNDS`.
2. Replace `soil` and `engine_soil`.
3. Replace `days` and `engine_weather` with station history and a forecast.
4. Replace the groundwater, context and climate routes in `api/explorer.py`, and `LocalServices` in `api/services.py`.
5. Replace `spec/api/map-layers.json` with layers for your region.
6. Return real provenance, then remove the sample banner in `AppShell.tsx`.

## Not built yet

Accounts and saved fields, agent tools (MCP), a connected AI chat (its first five tools are built), freeze alerts, forecast checking, the developer page, boundary soil averaging and comparison with common schedules. Each has a file in `spec/features/`. Receipts are lost when the API restarts.

## Check before real use

Search the engine for `ASSUMPTION`. It marks default efficiencies, the mulch factor and the uncertainty spreads. Crop values come from FAO-56 and need local review.

## Rights

Sabal's name, logo, text and source code belong to its makers. This kit contains no Sabal source code, and the starter has its own name and theme. The screenshots and measured design values are for private reference, so keep them out of anything you publish. Sabal's notes say the FAWN weather network publishes no licence; ask for written permission before you redistribute its data.
