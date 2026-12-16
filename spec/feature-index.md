# Feature index

| Feature | Route | Evidence | In the starter |
|---|---|---|---|
| [App shell](features/01-app-shell.md) | `All pages` | Seen live | Built |
| [Home](features/02-home.md) | `/` | Seen live | Built |
| [Location search](features/03-location-search.md) | `Home, Explorer, Advisor` | Seen live | Built |
| [Explorer map](features/04-explorer-map.md) | `/explore` | Seen live | Built, without saved-location markers |
| [Map layers](features/05-map-layers.md) | `/explore` | Seen live | Built |
| [Explorer: Summary tab](features/06-explorer-summary.md) | `/explore?tab=summary` | Seen live | Built |
| [Explorer: Soil tab](features/07-explorer-soil.md) | `/explore?tab=soil` | Seen live | Built for points; boundary averaging is not built |
| [Explorer: Weather tab](features/08-explorer-weather.md) | `/explore?tab=weather` | Seen live | Built, without custom period and station choice |
| [Forecast and alerts](features/09-forecast.md) | `/explore?tab=weather` | Seen live | Built |
| [Explorer: Groundwater tab](features/10-groundwater.md) | `/explore?tab=groundwater` | Seen live | Built, without monthly medians |
| [Explorer: Context tab](features/11-context.md) | `/explore?tab=context` | Seen live | Built |
| [Explorer: Climate tab](features/12-climate.md) | `/explore?tab=climate` | Seen live | Built, without annual totals |
| [Explorer: Sources tab](features/13-sources.md) | `/explore?tab=sources` | Seen live | Built |
| [Export and print](features/14-export.md) | `/explore` | Seen live | JSON, weather CSV, forecast CSV and print built |
| [Advisor: five-step setup](features/15-advisor-setup.md) | `/advisor` | Step 1 seen live; steps 2 to 5 inferred | Built, without map, boundary, station choice and wetted percent |
| [Advisor: daily decision](features/16-advisor-result.md) | `/advisor` | Inferred from interface labels and the API schema | Built, without schedule comparison |
| [Advisor: what-if scenarios](features/17-what-if.md) | `/advisor` | Inferred from interface labels and the API schema | Built, with three preset scenarios |
| [Field records](features/18-field-records.md) | `/advisor and /fields` | Inferred from interface labels and the API schema | Built in the setup |
| [Accounts and saved fields](features/19-accounts-fields.md) | `/fields` | Sign-in page seen live; the rest inferred | Specification only |
| [Receipts](features/20-receipts.md) | `/receipts/{id}` | Inferred from interface labels and the API schema | Built, in-memory storage |
| [Methods and forecast checking](features/21-methods-checkplot.md) | `/methods` | Seen live | Short methods page built; forecast checking is specification only |
| [Developer API page](features/22-web-api-page.md) | `/web-api` | Seen live | Specification only; FastAPI serves its own page at /docs |
| [Agent tools (MCP)](features/23-mcp.md) | `/mcp` | Seen live | Specification only |
| [AI chat](features/24-chat.md) | `All pages` | Panel seen live; no message was sent | Panel built; no model connected |
| [Freeze alerts](features/25-freeze-alerts.md) | `Through chat` | Read from the published tool description | Specification only |
