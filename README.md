# Field advisor for Finland

An agentic field advisor for Finnish farms: irrigation decisions, frost risk and the growing season, built from a modular study of the Sabal Field Advisor reference site. `spec/finland/` explains the Finnish adaptation; the rest of `spec/` records what the reference site does.

By default the app runs on **synthetic Finnish sample data** and works offline. With `FIELD_DATA=live` it asks every Finnish and European source it can reach through one unified data layer (national institutes first, European services as fallback and gap fill). Do not use it for real irrigation decisions until the live sources and the assumptions in `spec/finland/README.md` are checked.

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

All data goes through one unified data layer, `engine/data_sources/hub` (design: `spec/data/data-layer.md`). Think of it as a hospital switchboard: each question (rain at this field, last 30 days) goes to the best specialist on duty, a second one fills the gaps, and the answer says who supplied every value.

- `FIELD_DATA=sample` (default): synthetic data only, offline, never calls a provider.
- `FIELD_DATA=live`: Finnish sources first (FMI, GTK, MML, Syke, Ruokavirasto, Traficom, Luke, Statistics Finland, Digitraffic), European ones behind them (ERA5-Land, ECMWF, Open-Meteo, EDO, EEA, Copernicus Sentinel and CLMS, CAMS, C3S, GloFAS, AGRI4CAST, SoilGrids, LUCAS, Eurostat). Sources without credentials are skipped with a reason. `FIELD_EU=0` leaves the European tier out.
- `FIELD_CACHE_DIR=/path` keeps the answer cache on disk; `FIELD_FUSE_SLOW=1` lets slow CDS requests fill gaps.
- Every answer carries `quality` (provider, kind, confidence, flags such as `fallback`, `gap_filled`, `sample`, `stale_cache`), provenance and the attempt trail.

Routes: `/api/data/sources` (chains and readiness), `/api/data/health`, `/api/data/{variable}`. Agent tools: `get_field_data`, `check_data_sources`. Live check on your own machine: `PYTHONPATH=engine:api:. python scripts/check_data_hub.py --full`. Offline catalogue: `PYTHONPATH=engine:api:. python -m data_sources.hub sources`.

To add a provider, write the connector in `engine/data_sources/fi/` or `eu/` and give its module a `hub_capabilities()` function; the hub finds it on start. Access, licences and formats: `spec/data/sources-eu.md` and `spec/finland/national-sources.md`.

## Not built yet

Accounts and saved fields, agent tools over MCP, a connected AI chat (six tools are built), live groundwater level data, frost alert subscriptions, forecast checking, the developer page, boundary soil averaging and comparison with common schedules. Each has a file in `spec/features/`. Receipts are lost when the API restarts.

## Check before real use

Search the engine for `ASSUMPTION`. It marks default efficiencies, Finnish soil water values, frost thresholds, crop stage lengths and the uncertainty spreads. `spec/finland/README.md` lists them for review with Finnish experts.

## Rights

Sabal's name, logo, text and source code belong to its makers. This kit contains no Sabal source code, and the starter has its own name and theme. The screenshots and measured design values are for private reference, so keep them out of anything you publish.
