# Field advisor for Finland

An agentic field advisor for Finnish farms: irrigation decisions, frost risk and the growing season, built from a modular study of the Sabal Field Advisor reference site. `spec/finland/` explains the Finnish adaptation; the rest of `spec/` records what the reference site does.

By default the app runs on **synthetic Finnish sample data** and works offline. With `FIELD_DATA=live` it uses FMI weather, MML place search and the GTK soil map. Do not use it for real irrigation decisions until the live sources and the assumptions in `spec/finland/README.md` are checked.

## Folders

| Folder | Holds |
|---|---|
| `spec/finland/` | Start here: Finnish domain model, data sources, assumptions and how to go live |
| `spec/feature-index.md` | Reference site: all 25 features with evidence and build status |
| `spec/features/` | One file per feature: interface, rules, API, components, acceptance checks |
| `spec/features.json` | The same inventory for scripts or AI tools |
| `spec/design/` | Measured colours, type and layout, plus a component inventory |
| `spec/api/` | Endpoints, request schema, response shapes, map layers, agent tools |
| `spec/agent/` | The AI agent, module by module: loop, tool contract, 17 tools, safety, tests and build plan |
| `spec/data/` | Data sources, terms and unit conversions; Finnish agronomy knowledge base in `finland-agronomy.md` |
| `spec/screenshots/` | Ten reference screens |
| `engine/fieldwater/` | Python water-balance engine, Finnish crops, soil classes and season indicators |
| `engine/data_sources/fi/` | Adapters for FMI, MML and GTK, the Finland coverage polygon and offline sample data |
| `agent/` | Tool layer for the AI assistant: result format, registry and six tools including the Finnish frost and season check, with tests |
| `api/` | FastAPI server; `datasource.py` switches between sample and live Finnish data |
| `web/` | React and TypeScript interface |

## Website (GitHub Pages)

https://farmer-advisor.github.io is built by `.github/workflows/pages.yml` on every push to `main`. Pages cannot run the Python API, so by default the site uses a snapshot of the API's sample-mode answers (`scripts/build_static_api.py`, written to `web/public/sample-api/`):

- Explorer: every point inside Finland shows the nearest of the 35 sample sites; points outside get the out-of-coverage answer.
- Irrigation advisor: only the demo field ("Load the demo field") can be calculated; other fields get a message saying the API is needed.

To use a hosted API instead, set the repository variable `API_BASE_URL` (Settings > Secrets and variables > Actions > Variables) to the API's address, and run the API with `CORS_ORIGINS=https://farmer-advisor.github.io`. In the web code, `web/src/lib/config.ts` decides which mode is used; locally, `VITE_API_BASE_URL= npm run build` makes the static build.

## Run it

You need Python 3.11 or newer and Node 22 or newer. Run these from this folder.

```bash
pip install -r requirements.txt
PYTHONPATH=engine:api:. python -m pytest engine api agent
PYTHONPATH=engine:api:. python -m agent list
PYTHONPATH=engine:api:. python -m agent run search_location '{"query": "Jokioinen"}'
PYTHONPATH=engine:api:. uvicorn main:app --reload --port 8000   # add FIELD_DATA=live for real data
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

## Sample and live data

Think of `api/datasource.py` as a wall of sockets. `SampleSource` and `LiveSource` have the same plugs (`daily`, `forecast`, `soil`, `places`), so the engine, API and agent tools never know which one is connected. To add a provider, write an adapter in `engine/data_sources/` and call it from `LiveSource`. See `spec/finland/README.md` for the live setup and `scripts/check_live_sources.py` to test it.

European sources (Copernicus Sentinel-2/1 and CLMS, ERA5-Land, ECMWF open forecasts, JRC AGRI4CAST, SoilGrids and LUCAS soil, EUMETSAT, Eurostat) live in `engine/data_sources/eu/`. Set `FIELD_DATA=live FIELD_EU=1` to use them as fallbacks and gap fillers behind the Finnish services, and run `PYTHONPATH=engine python -m data_sources.eu check` to see what is configured. Access, licences and formats: `spec/data/sources-eu.md`.

## Not built yet

Accounts and saved fields, agent tools over MCP, a connected AI chat (six tools are built), live groundwater, context and climate data, frost alert subscriptions, forecast checking, the developer page, boundary soil averaging and comparison with common schedules. Each has a file in `spec/features/`. Receipts are lost when the API restarts.

## Check before real use

Search the engine for `ASSUMPTION`. It marks default efficiencies, Finnish soil water values, frost thresholds, crop stage lengths and the uncertainty spreads. `spec/finland/README.md` lists them for review with Finnish experts.

## Rights

Sabal's name, logo, text and source code belong to its makers. This kit contains no Sabal source code, and the starter has its own name and theme. The screenshots and measured design values are for private reference, so keep them out of anything you publish.
