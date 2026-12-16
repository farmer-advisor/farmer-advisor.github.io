"""Writes the spec/ folder from one structured inventory."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "spec"
SEEN, INFER = "Seen live", "Inferred from interface labels and the API schema"

# id, title, route, evidence, starter status, purpose, interface, behaviour, api, components, acceptance
F = [
("01-app-shell", "App shell", "All pages", SEEN, "Built",
 "Shared frame: navigation, unit system, theme and footer.",
 ["Sticky 56 px header: logo, five links (Explorer, Irrigation Advisor, Fields, Methods, API)", "US or Metric switch, theme button, account link", "Mobile menu with the same links and controls", "Footer with disclaimer, links and build number", "Skip-to-content link"],
 ["Active link has a 2 px accent underline", "Theme cycles through light, dark and system", "Units and theme persist in the browser (`units`, `theme`)", "Switching units converts display only; stored values stay metric", "Page-level error screen with reload"],
 ["GET /api/app-info"], ["layout/AppShell", "common/Segmented"],
 ["Reload keeps units and theme", "All controls work by keyboard"]),
("02-home", "Home", "/", SEEN, "Built",
 "Explain the product and send visitors to one of the two tools.",
 ["Headline, one-sentence description and search box", "Example field link and setup link", "Region map drawn as SVG with latitude lines and station dots", "Four-part sky, crop, root zone and groundwater cross-section", "Two tool links", "Sample receipt", "Four stated limits", "Public data credits"],
 ["Choosing a search result opens the Explorer at that point", "Station dots fade in; motion stops when reduced motion is requested"],
 ["GET /api/geocode", "GET /api/stations"], ["pages/Home", "search/LocationSearch"],
 ["Search result opens /explore with lat and lon"]),
("03-location-search", "Location search", "Home, Explorer, Advisor", SEEN, "Built",
 "Find a place, address or ZIP code.",
 ["Search input with icon and clear button", "Suggestion list", "Messages for no match and service failure"],
 ["Starts at 2 characters, maximum 200", "Result carries label, kind, lat, lon, county and source", "Combobox pattern: arrow keys, Enter, Escape", "Cancel the previous request when the text changes"],
 ["GET /api/geocode?q="], ["search/LocationSearch"],
 ["A slow old response never replaces a newer one"]),
("04-explorer-map", "Explorer map", "/explore", SEEN, "Built, without saved-location markers",
 "Choose a point or draw a field.",
 ["Full-height map beside a detail panel; stacked below 900 px", "Zoom, layers, satellite, draw boundary, my location, map centre", "Pin for the chosen point, station markers, well markers", "Scale bar, attribution and active-layer legend"],
 ["Click or tap selects a point", "Keyboard: arrows pan, plus and minus zoom, Enter selects the centre", "Point and open tab live in the URL: lat, lon, tab", "A drawn boundary replaces point soil with area-weighted soil", "Rejects points outside the region and boundaries larger than one field", "Handles denied or failed geolocation", "Falls back to imagery when the street map fails"],
 ["GET /api/explorer/location", "POST /api/explorer/soil"], ["map/MapView", "pages/Explorer"],
 ["Opening a copied URL restores point and tab", "Map click works with every layer visible"]),
("05-map-layers", "Map layers", "/explore", SEEN, "Built",
 "Show agency map layers above the base map.",
 ["Panel grouped by Basemap, Points, Soil, Weather, Regulatory and Hazard", "Checkbox, opacity slider, description, caveat and source per layer", "Drought legend D0 to D4"],
 ["Layers load only from their minimum zoom", "Shows a warning if tiles fail", "Definitions come from the server, see ../api/map-layers.json"],
 ["GET /api/layers", "GET /api/stations.geojson"], ["map/LayerPanel", "map/MapView"],
 ["Each visible layer shows its credit"]),
("06-explorer-summary", "Explorer: Summary tab", "/explore?tab=summary", SEEN, "Built",
 "Answer the main questions about a point at a glance.",
 ["Place name, coordinates, save, copy, ask and export buttons", "Cards: dominant soil, root-zone water, 30-day rain, 30-day ET, 7-day rain, drought, rain against normal, nearest well", "Small bar or line chart in rain, ET, forecast and drought cards"],
 ["Each card opens its tab", "Each card shows its kind of number", "Cards appear as their section loads; one failure does not block others"],
 ["GET /api/explorer/summary and all section endpoints"], ["explorer/SummaryTab", "common/StatCard", "common/KindBadge"],
 ["A failed provider leaves the other cards usable"]),
("07-explorer-soil", "Explorer: Soil tab", "/explore?tab=soil", SEEN, "Built for points; boundary averaging is not built",
 "Show the mapped soil and how much water it holds.",
 ["Map unit: symbol, name, survey area and version", "Facts: drainage class, hydrologic group, storage 0 to 100 cm, shallowest water table, flooding", "Component table: name, share, drainage, group, slope, profile button", "Horizon drawing with depth scale, texture colours, bedrock hatch and root-zone line", "Horizon table: depths, texture, sand, silt, clay, organic matter, pH, bulk density, Ksat, available water", "Root-zone water with low, representative and high values"],
 ["Choosing another component redraws the profile", "Root zone stops at a restrictive layer", "With a boundary, map units are listed by area share", "Missing values show n/a"],
 ["GET /api/explorer/soil", "POST /api/explorer/soil"], ["explorer/SoilTab", "explorer/HorizonProfile"],
 ["Null horizons such as bedrock never show as zero"]),
("08-explorer-weather", "Explorer: Weather tab", "/explore?tab=weather", SEEN, "Built, without custom period and station choice",
 "Compare recent rain with crop water demand.",
 ["Period: 7, 30, 90 days or custom", "Station menu with distance and good, fair or poor match", "Latest observation: temperature, humidity, wind, solar, rain today, soil temperature", "Totals: gauge rain, radar rain, two ET methods, days with data", "Charts: daily rain, high and low temperature, daily ET, cumulative rain against ET", "Daily table and nearby station list"],
 ["Period limit is 366 days and cannot end in the future", "Missing days are gaps, never zero", "Gauge rain belongs to the station; radar rain belongs to the point", "Each chart has a table view, notes and downloads"],
 ["GET /api/explorer/weather?start=&end=&station="], ["explorer/WeatherTab", "charts/ChartCard"],
 ["Totals state how many days had data"]),
("09-forecast", "Forecast and alerts", "/explore?tab=weather", SEEN, "Built",
 "Show the week ahead.",
 ["Seven day cards: high, low, rain chance, expected rain, forecast ET", "Active weather alerts or a clear message", "Forecast office and issue time"],
 ["Response also includes hourly temperature and humidity", "Temperature, rain and ET follow the unit switch"],
 ["GET /api/explorer/forecast"], ["explorer/ForecastStrip"],
 ["Issue time is always visible"]),
("10-groundwater", "Explorer: Groundwater tab", "/explore?tab=groundwater", SEEN, "Built, without monthly medians",
 "Give regional groundwater context.",
 ["Radius: 10, 25 or 50 km", "Warning that a well is not the field's water table", "Well cards: name, distance, aquifer, depth, latest level, 30-day change, long-term trend", "Two-year depth chart with monthly median"],
 ["Depth axis is inverted", "API default radius is 15 km; the interface starts at 25 km", "Trend: Theil-Sen slope of annual medians with a Mann-Kendall p value", "Recent readings are marked provisional"],
 ["GET /api/explorer/groundwater?radiusKm="], ["explorer/GroundwaterTab"],
 ["Gaps in the record stay as gaps"]),
("11-context", "Explorer: Context tab", "/explore?tab=context", SEEN, "Built",
 "Show rules and hazards that apply at the point.",
 ["Basin plan, springs protection and flood zone cards", "Drought bars: none, D0 to D4", "Weekly history of D1 or worse"],
 ["Drought categories are cumulative", "Wording gives context, never a compliance decision"],
 ["GET /api/explorer/context"], ["explorer/ContextTab"],
 ["Drought map date is visible"]),
("12-climate", "Explorer: Climate tab", "/explore?tab=climate", SEEN, "Built, without annual totals",
 "Compare this year's rain with normal.",
 ["Year to date, normal to date, percent of normal", "Monthly chart: this year, last year, normal", "Annual chart with partial years marked"],
 ["Normal period is 1991 to 2020", "Future months are blank"],
 ["GET /api/explorer/climate"], ["explorer/ClimateTab"],
 ["A partial year is never drawn as complete"]),
("13-sources", "Explorer: Sources tab", "/explore?tab=sources", SEEN, "Built",
 "List every retrieval behind the panel.",
 ["Grouped by section: dataset, URL, retrieval time, cache age, period, licence, attribution, hash, notes"],
 ["Notes record unit conversions and known caveats", "Links open in a new tab"],
 ["provenance in every section response"], ["explorer/SourcesTab"],
 ["Every section contributes at least one source"]),
("14-export", "Export and print", "/explore", SEEN, "JSON, weather CSV, forecast CSV and print built",
 "Let users keep the data.",
 ["Menu: full report JSON; CSV for daily weather, forecast, each well and climate; print report", "Horizon CSV on the Soil tab"],
 ["Print hides controls and uses a white theme", "CSV headers include units"],
 [], ["explorer/ExportMenu", "lib/export"],
 ["CSV cells with commas or quotes open correctly"]),
("15-advisor-setup", "Advisor: five-step setup", "/advisor", "Step 1 seen live; steps 2 to 5 inferred", "Built, without map, boundary and station choice",
 "Collect what the water balance needs.",
 ["Step 1: point or boundary, name, area (acres or ha), station, water table, measured available water, root depth", "Step 2: crop, planting date, expected end date", "Step 3: system, rate, efficiency, hours per day, shortest event, blocked weekdays, mulch, wetted percent", "Step 4: field records", "Step 5: review with edit links and missing inputs", "Side panel: station and soil found for the point"],
 ["Draft persists in the browser; Start over clears it", "Limits: efficiency 30 to 100, hours above 0 to 24, shortest event 0 to 720 minutes, wetted 5 to 100", "Unsupported systems are explained before the last step"],
 ["GET /api/app-info", "POST /api/advisor/check"], ["advisor/SetupWizard", "advisor/RecordsEditor"],
 ["Reload keeps the draft", "Errors sit next to their field"]),
("16-advisor-result", "Advisor: daily decision", "/advisor", INFER, "Built, without schedule comparison",
 "Say what to do today and why.",
 ["Decision: irrigate, skip or monitor, with depth and run time", "Scope badge: operational or experimental", "Root-zone gauge with stress threshold", "Next 3 days of crop use and rain; next irrigation date", "7-day schedule with blocked days", "14-day depletion chart with 10th to 90th percentile range", "Daily share of scenarios with stress", "Which input matters most", "Comparison with fixed-interval, threshold and checkbook schedules"],
 ["Valid for today only", "Ranges are labelled as not calibrated", "Three outcomes: ok, needs_input, refused", "Recompute, edit setup, save field, log record, open receipt"],
 ["POST /api/advisor/recommend"], ["advisor/DecisionCard", "advisor/RootZoneGauge", "advisor/ResultView"],
 ["No rate means no run time, with an explanation", "Unknown starting water never gives a decision"]),
("17-what-if", "Advisor: what-if scenarios", "/advisor", INFER, "Built, with three preset scenarios",
 "Compare one change with today's plan.",
 ["Delay 1 to 6 days", "Apply less: factor 0 to 2", "Heavy rain on day 0 to 6", "Ignore forecast rain", "Switch system"],
 ["Up to 6 scenarios", "All use the same simulated weather", "Reports water applied and saved, stress days, lowest Ks and drainage", "Never reports yield"],
 ["POST /api/advisor/scenarios"], ["advisor/ScenarioPanel"],
 ["A scenario equal to the baseline gives identical results"]),
("18-field-records", "Field records", "/advisor and /fields", INFER, "Built in the setup",
 "Keep the water balance tied to what happened.",
 ["Irrigation: date with depth or run time", "Rain gauge: date and depth", "Soil moisture: date, volumetric percent 0 to 70, sensor depth", "Thoroughly wet: date only"],
 ["Only confirmed events, never planned ones", "Up to 200 per request", "Run time needs a system rate", "Saved records show their origin: user, chat or sensor"],
 ["POST and DELETE /api/fields/{id}/events"], ["advisor/RecordsEditor"],
 ["Adding a record updates the decision"]),
("19-accounts-fields", "Accounts and saved fields", "/fields", "Sign-in page seen live; the rest inferred", "Specification only",
 "Keep field setups and records between visits.",
 ["Sign in and create account with email and password (10 characters or more)", "Field list, add field, open, edit, delete", "Claim a field that was set up in the chat", "Export my data, sign out, delete account"],
 ["The site states that it stores a password hash, not the password", "Deleting the account removes fields and records"],
 ["/api/auth/register, login, logout, me, export, account", "/api/fields, /api/fields/{id}, /events, /claim, /chat-token"], ["pages/Fields (placeholder)"],
 ["One user can never read another user's field", "Use a maintained authentication library"]),
("20-receipts", "Receipts", "/receipts/{id}", INFER, "Built, in-memory storage",
 "Let anyone check how a result was made.",
 ["Inputs, result, sources with retrieval times, methods, engine version, hash", "Copy link, raw JSON"],
 ["SHA-256 over canonical JSON", "A mismatch shows a strong warning", "Receipts of saved fields open only for the owner"],
 ["GET /api/receipts/{id}"], ["pages/Receipt"],
 ["Changing any stored value fails the check"]),
("21-methods-checkplot", "Methods and forecast checking", "/methods", SEEN, "Short methods page built; forecast checking is specification only",
 "Explain the science and report accuracy.",
 ["Number kinds, models with citations, sources, limits, privacy", "Skill table: site, lead 1 to 7 days, n, MAE, RMSE, bias, skill against persistence, period"],
 ["Checks soil water (0 to 30 cm, m3/m3) against public sensors", "Shows n/a below 30 verified forecasts", "Reference sites are grass, not irrigated fields"],
 ["GET /api/checkplot/summary"], ["pages/Methods"],
 ["Skill = 1 - error / persistence error; negative means worse than persistence"]),
("22-web-api-page", "Developer API page", "/web-api", SEEN, "Specification only; FastAPI serves its own page at /docs",
 "Document the public API.",
 ["Example request and response", "Endpoints generated from the OpenAPI file, each with a live request form", "Agent setup, rate limits, error format, terms"],
 ["120 requests a minute; 20 for model runs", "Errors are {error, message}"],
 ["GET /api/openapi.json"], [], ["The list always matches the running server"]),
("23-mcp", "Agent tools (MCP)", "/mcp", SEEN, "Specification only",
 "Give AI agents the same functions as the website.",
 ["17 tools, listed in ../api/mcp-tools.json"],
 ["Stateless HTTP, POST only", "Listing is open; running a tool needs a bearer token", "Fields saved without an account expire 30 days after last use"],
 ["POST /mcp"], [], ["Tool results match the web API for the same input"]),
("24-chat", "AI chat", "All pages", "Panel seen live; no message was sent", "Panel built; no model connected",
 "Answer questions using the same tools.",
 ["Floating button and side panel", "Suggested questions, progress steps, charts inside answers", "New chat, close, retry, disclaimer"],
 ["Conversation survives page changes", "Shows which tool is running", "Asks before saving records or contacts", "Numbers come from tools, not from the model"],
 ["POST /api/chat/conversations", "POST /api/chat/conversations/{id}/messages", "GET /api/chat/conversations/{id}/turns/{turn}"], ["chat/ChatPanel"],
 ["An interrupted answer can be retried"]),
("25-freeze-alerts", "Freeze alerts", "Through chat", "Read from the published tool description", "Specification only",
 "Warn growers about cold nights.",
 ["Text or email for one point until April 30"],
 ["Triggers: forecast low of 34 F or lower in the next 3 mornings, or an official frost or freeze notice", "One follow-up if the threat grows", "Needs explicit consent and a confirmed contact", "The site currently runs this in test mode"],
 ["MCP tool subscribe_freeze_alert"], [], ["Every message has a way to stop"]),
]


def write(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text, indent=2) + "\n")


def bullets(rows, code=False):
    return "\n".join(f"- `{r}`" if code else f"- {r}" for r in rows) or "- None"


index = ["# Feature index\n", "| Feature | Route | Evidence | In the starter |", "|---|---|---|---|"]
for (fid, title, route, evidence, status, purpose, ui, behave, api, comps, accept) in F:
    write(f"features/{fid}.md", f"""# {title}

{purpose}

| | |
|---|---|
| Route | `{route}` |
| Evidence | {evidence} |
| In the starter | {status} |

## Interface

{bullets(ui)}

## Behaviour and rules

{bullets(behave)}

## API

{bullets(api, True)}

## Starter components (web/src)

{bullets(comps, True)}

## Done when

{bullets(accept)}
""")
    index.append(f"| [{title}](features/{fid}.md) | `{route}` | {evidence} | {status} |")
write("feature-index.md", "\n".join(index) + "\n")
write("features.json", [dict(zip(("id", "title", "route", "evidence", "starterStatus", "purpose", "interface",
                                  "behaviour", "api", "components", "acceptance"), f)) for f in F])

light = dict(bg="#f3efe5", surface="#fbf9f3", surface2="#eee9dc", surface3="#e3dccb", text="#14261d", text2="#3d4d43", text3="#59665d",
             border="#d9d1bf", borderStrong="#877f6c", divider="#e6dfd0", primary="#1f5a40", primaryHover="#15412e", primarySoft="#dfeae2",
             accent="#b8741f", accentSoft="#f5e8d2", water="#2a66a8", et="#b8650f", stress="#b42318", soil="#8b5e3c", notice="#875800", focus="#2a66a8",
             chartRain="#2a66a8", chartIrrigation="#1f9494", chartModel="#1f5a40", chartReference="#59665d")
dark = dict(bg="#0d1611", surface="#131e18", surface2="#19261f", surface3="#203027", text="#ece6d8", text2="#bcc2b6", text3="#959e93",
            border="#25332b", borderStrong="#5f6d64", divider="#1d2a23", primary="#86c9a0", primaryHover="#a3d9b8", primarySoft="#14281d",
            accent="#e0a352", accentSoft="#2c2214", water="#6fa8ec", et="#e39a4f", stress="#f07b6e", soil="#c99a72", notice="#e3b341", focus="#8cc0ff",
            chartRain="#5b86d8", chartIrrigation="#26a3a3", chartModel="#86c9a0", chartReference="#959e93")
write("design/observed-tokens.json", {
    "note": "Measured on the reference site on 2026-12-15, for study. The starter uses its own palette in web/src/styles/tokens.css.",
    "fonts": {"display": "Fraunces Variable", "body": "IBM Plex Sans", "mono": "IBM Plex Mono"},
    "light": light, "dark": dark, "radiusPx": [4, 7, 10, 999], "spacePx": [4, 8, 12, 16, 24, 32, 48, 64],
    "headerHeightPx": 56, "contentMaxPx": 1200, "easing": "cubic-bezier(.2, 0, 0, 1)",
    "breakpointsPx": {"maxWidth": [479, 599, 699, 899, 999, 1099], "minWidth": [1100]},
    "otherMedia": ["prefers-color-scheme: dark", "prefers-reduced-motion: reduce", "forced-colors: active", "print"]})
write("design/layout-and-type.md", """# Layout and type, as measured

Measured in dark theme at 1072 x 769 px on the Explorer page. Use these to understand proportions, then apply your own design.

| Element | Size (px) | Type | Padding and shape |
|---|---|---|---|
| Header | 56 high | 16 / 24.8 | No shadow, 1 px bottom line |
| Navigation link | 82 x 56 | 15, weight 500 | 0 12 |
| Unit switch option | 30 high | 13, weight 600 | 0 10, selected option filled |
| Icon button | 36 x 36 | n/a | Radius 4 |
| Panel title | n/a | Serif 22 / 23.8, weight 560 | n/a |
| Section title | n/a | 17 / 21.3, weight 600 | n/a |
| Tab | 42 high | 13, weight 600 | 10 9, 2 px underline when selected |
| Card | Panel width | n/a | 16, radius 10, thin border |
| Chart card | Panel width x 393 | n/a | 16 16 12, radius 10 |
| Select | 34 high | 14 | 4 28 4 10, radius 4 |
| Chat button | 134 x 42 | 15, weight 500 | 9 18 9 12, fully rounded |

## Layout rules

- Content is at most 1,200 px wide. The Explorer uses the full width, with about 60% map and 40% panel.
- Summary cards form a two-column grid inside the panel.
- The panel scrolls on its own while the map stays in place.
- Motion covers fade, slide, skeleton shimmer and pin pulse. All of it stops for reduced motion.
- Chart colour always means the same thing: rain, irrigation, ET, soil, groundwater, stress and model each keep one colour.
""")
write("design/component-inventory.md", """# Component inventory

Component families found on the reference site, with the matching file in `web/src/components`.

| Family | Parts and variants | Starter file |
|---|---|---|
| Button | Primary, secondary, ghost, small, icon, small icon | `styles/app.css` |
| Segmented switch | Normal, small | `common/Segmented.tsx` |
| Tabs | Scrollable list, icon, panel | `common/Tabs.tsx` |
| Card | Normal, tight, head, subtitle | `styles/app.css` |
| Stat | Label, value, unit, note, kind, mini chart | `common/StatCard.tsx` |
| Kind badge | Observed, estimated, derived, forecast, modeled, mapped, interpretation; compact form | `common/KindBadge.tsx` |
| Statement | Information or notice, text, kind, basis | `common/Statements.tsx` |
| Data section | Loading, empty, outside region, error, retry | `common/DataSection.tsx` |
| Chart card | Title, plot, legend, notes, table, download | `charts/ChartCard.tsx` |
| Map | Toolbar, overlays, legend, pin, markers | `map/MapView.tsx` |
| Layer panel | Group, checkbox, opacity, caveat, credit | `map/LayerPanel.tsx` |
| Forecast strip | Day, temperature, rain chance, rain, ET | `explorer/ForecastStrip.tsx` |
| Horizon profile | Scale, layers, root-zone line | `explorer/HorizonProfile.tsx` |
| Search | Field, icon, list, message | `search/LocationSearch.tsx` |
| Step wizard | Steps, form, review | `advisor/SetupWizard.tsx` |
| Record list | Four record types, add, delete | `advisor/RecordsEditor.tsx` |
| Root-zone gauge | Fill and stress threshold | `advisor/RootZoneGauge.tsx` |
| Chat | Button, panel, suggestions, composer | `chat/ChatPanel.tsx` |

## Technology seen

| Part | Finding |
|---|---|
| Framework | React, with a separate script per page |
| Charts | ECharts |
| Map | MapLibre GL, OpenFreeMap street tiles, USGS imagery |
| Icons | Lucide |
| Styles | CSS custom properties with block-and-modifier class names |
| Fonts | Served from the site itself |
| Server | Not visible |
""")

lat = {"lat": "number, required", "lon": "number, required"}
write("api/endpoints.json", {
    "conventions": {"section": ["status", "data", "warnings[]", "provenance[]", "generatedAt"],
                    "status": ["ok", "partial", "no_data", "out_of_coverage", "error"], "error": ["error", "message"],
                    "rateLimitPerMinute": {"default": 120, "modelRuns": 20},
                    "adviceHeader": "x-sabal-request: 1 on the reference site; x-app-request: 1 in the starter"},
    "public": [
        {"method": "GET", "path": "/api/geocode", "params": {"q": "string, 2 to 200 characters"}, "data": ["results[]: label, kind, lat, lon, county, source"]},
        {"method": "GET", "path": "/api/explorer/location", "params": lat, "data": ["inFlorida", "county{name,fips}", "place", "timeZone"]},
        {"method": "GET", "path": "/api/explorer/summary", "params": lat, "data": ["headline", "statements[]"]},
        {"method": "GET", "path": "/api/explorer/soil", "params": lat, "data": ["query", "mapUnits[]", "rootZone", "statements[]"]},
        {"method": "POST", "path": "/api/explorer/soil", "body": {"boundary": "GeoJSON Polygon, 1 to 5 rings, 4 to 500 points each"}},
        {"method": "GET", "path": "/api/explorer/weather", "params": {**lat, "start": "date", "end": "date", "station": "3 digits"},
         "data": ["stations[]", "primaryStation", "latest", "period", "daily[]", "radarRain", "totals", "statements[]"]},
        {"method": "GET", "path": "/api/explorer/forecast", "params": lat, "data": ["issuedAt", "office", "days[]", "hourly[]", "alerts[]", "statements[]"]},
        {"method": "GET", "path": "/api/explorer/groundwater", "params": {**lat, "radiusKm": "1 to 50, default 15"}, "data": ["searchRadiusKm", "wells[]", "statements[]"]},
        {"method": "GET", "path": "/api/explorer/context", "params": lat, "data": ["location", "bmap", "springs", "floodZone", "drought", "statements[]"]},
        {"method": "GET", "path": "/api/explorer/climate", "params": lat, "data": ["kind", "source", "annual[]", "monthly[]", "yearToDate", "statements[]"]},
        {"method": "POST", "path": "/api/advisor/check", "body": {"config": "partial setup", "events": "0 to 200", "fieldId": "optional"}},
        {"method": "POST", "path": "/api/advisor/recommend", "body": {"config": "full setup", "events": "0 to 200", "options": "horizonDays 3 to 7, members 100 to 2000, seed"}},
        {"method": "POST", "path": "/api/advisor/scenarios", "body": {"config": "full setup", "scenarios": "1 to 6", "options": "as above"}},
        {"method": "GET", "path": "/api/receipts/{id}", "params": {"id": "rcpt_ followed by lowercase letters and digits"}},
        {"method": "GET", "path": "/api/app-info"}, {"method": "GET", "path": "/api/stations"}, {"method": "GET", "path": "/api/stations.geojson"},
        {"method": "GET", "path": "/api/layers"},
        {"method": "GET", "path": "/api/checkplot/summary", "data": ["status", "startedAt", "forecastsIssued", "forecastsVerified", "sites[]", "rows[]", "note"]}],
    "privateInferred": ["/api/auth/me", "/api/auth/register", "/api/auth/login", "/api/auth/logout", "/api/auth/export", "/api/auth/account",
                        "/api/fields", "/api/fields/{id}", "/api/fields/{id}/events", "/api/fields/{id}/events/{eventId}", "/api/fields/{id}/chat-token",
                        "/api/fields/claim", "/api/chat/conversations", "/api/chat/conversations/{id}/messages", "/api/chat/conversations/{id}/turns/{turnId}"]})

write("api/response-shapes.ts", """// Field names observed in live responses on 2026-12-15. Values are not copied.
// Advisor responses are not here: the reference site does not publish their format.

export interface Provenance {
  source: string; dataset: string; url: string; retrievedAt: string; license: string; attribution: string;
  cache: { hit: boolean; ageSeconds: number }; contentHash?: string; notes: string[];
  period?: { start: string; end: string }; request?: { method: string; body: string };
}
export interface Statement { id: string; text: string; kind: string; basis: string; severity?: 'info' | 'notice' }
export interface Section<T> {
  status: 'ok' | 'partial' | 'no_data' | 'out_of_coverage' | 'error';
  data: T | null; warnings: { code: string; message: string }[]; provenance: Provenance[]; generatedAt: string;
}
export interface Station {
  network: string; id: string; name: string; lat: number; lon: number; elevationM?: number; distanceKm?: number;
  bearingDeg?: number; hasSoilMoisture?: boolean;
  representativeness?: { distanceKm: number; elevationDiffM: number | null; note: string; level: string };
}
export interface Series {
  id: string; variable: string; label: string; unit: string; kind: string; resolution: string; timeZone: string;
  aggregation?: string; heightM?: number; method?: string; station?: Station; provenance: Provenance;
  points: { t: string; v: number | null; end?: string; flag?: string }[];
}
export interface Horizon {
  name: string; topCm: number; bottomCm: number; texture: string;
  sandPct: number | null; siltPct: number | null; clayPct: number | null; omPct: number | null; ph: number | null;
  bulkDensityGcm3: number | null; ksatUmS: number | null; awcCmCm: { low: number | null; rep: number | null; high: number | null };
  fieldCapacityPctVol: number | null; wiltingPointPctVol: number | null;
}
export interface SoilData {
  query: { point?: { lat: number; lon: number } };
  mapUnits: {
    mukey: string; symbol: string; name: string; surveyArea: { symbol: string; name: string; version: string };
    drainageClass: string; hydrologicGroup: string; availableWaterStorage0to100cmCm: number;
    waterTableMinDepthCm: number | null; floodingFrequency: string;
    components: { name: string; pct: number; major: boolean; taxonomy: string; drainageClass: string; hydrologicGroup: string;
      slopePct: number; horizons: Horizon[]; restrictions: { kind: string; depthCm: number }[] }[];
  }[];
  rootZone: { depthCm: number; limitedBy: string | null; availableWaterMm: { low: number; rep: number; high: number };
    fieldCapacityPctVol: number | null; wiltingPointPctVol: number | null };
  statements: Statement[];
}
export interface WeatherData {
  stations: Station[]; primaryStation: Station; period: { start: string; end: string }; daily: Series[]; radarRain: Series;
  latest: { station: Station; observedAt: string; airTempC: number; relativeHumidityPct: number; windSpeedMs: number;
    windHeightM: number; solarRadiationWm2: number; rainTodayMm: number; soilTempC: number; provenance: Provenance };
  totals: { rainMm: number; radarRainMm: number; etoFao56Mm: number; etoFawnMm: number; daysWithData: number; daysInPeriod: number };
  statements: Statement[];
}
export interface ForecastData {
  issuedAt: string; office: string; alerts: unknown[]; hourly: Series[]; statements: Statement[];
  days: { date: string; tMaxC: number; tMinC: number; popPct: number; qpfMm: number; fretMm: number }[];
}
export interface GroundwaterData {
  searchRadiusKm: number; statements: Statement[];
  wells: { site: Station; wellDepthM: number; aquifer: string; change30dM: number; series: Series;
    latest: { date: string; depthToWaterM: number; approval: string };
    trend: { slopeMPerYear: number; years: number; n: number; method: string };
    monthlyMedians: { month: number; depthToWaterM: number; years: number }[] }[];
}
export interface ContextData {
  bmap: { inside: boolean; name: string | null; detail: string | null; url: string | null };
  springs: { inside: boolean; name: string | null; detail: string | null };
  floodZone: { zone: string; subtype: string; specialFloodHazardArea: boolean };
  drought: { mapDate: string; area: string; categoriesPct: Record<'none' | 'D0' | 'D1' | 'D2' | 'D3' | 'D4', number>;
    recent: { mapDate: string; D1plusPct: number }[] };
  statements: Statement[];
}
export interface ClimateData {
  kind: string; source: string; annual: { year: number; precipMm: number; complete: boolean }[];
  monthly: { month: number; normalMm: number; thisYearMm: number | null; lastYearMm: number }[];
  yearToDate: { thisYearMm: number; normalMm: number; pctOfNormal: number; throughDate: string }; statements: Statement[];
}
export interface CheckPlotRow {
  site: Station & { depthsIn: number[] }; variable: string; unit: string; horizonDays: number; n: number;
  mae: number | null; rmse: number | null; bias: number | null; skillVsPersistence: number | null; period: { start: string; end: string };
}
""")

write("api/mcp-tools.json", [{"name": n, "purpose": p, "writes": w} for n, p, w in [
    ("get_sabal_capabilities", "Coverage, crops, systems, sources and limits", False),
    ("search_location", "Up to five matching places", False),
    ("get_field_environment", "Overview of soil, weather, wells and context", False),
    ("get_field_soil_profile", "Soil for a point or boundary", False),
    ("get_weather_conditions", "Stations, observations, forecast and alerts", False),
    ("get_groundwater_context", "Nearby wells, change and trend", False),
    ("get_reference_et", "Daily reference ET and forecast ET", False),
    ("save_field_context", "Create or update a field setup, returns a private token", True),
    ("log_field_record", "Store an event the grower confirmed", True),
    ("generate_irrigation_advice", "Today's decision with plan and receipt", False),
    ("simulate_soil_water", "Day-by-day water balance", False),
    ("optimize_irrigation_schedule", "Multi-day plan and comparison with common schedules", False),
    ("run_uncertainty_analysis", "Depletion range, stress share and main drivers", False),
    ("compare_irrigation_scenarios", "What-if results on the same weather", False),
    ("explain_scientific_result", "Methods, inputs and seal of a receipt", False),
    ("get_validation_performance", "Forecast skill by site and lead time", False),
    ("subscribe_freeze_alert", "Alert subscription after consent and confirmation", True)]])

write("data/sources.md", """# Data sources

| Source | Service seen | Supplies | Update | Terms noted by the site |
|---|---|---|---|---|
| FAWN, UF/IFAS | fawn.ifas.ufl.edu | Station weather, station ET, soil moisture | 15 minutes | No licence published. Get written permission before public redistribution |
| NOAA NWS | Not checked | Forecast, rain amount, forecast ET, alerts | Several times a day | Public domain |
| USDA NRCS SSURGO | sdmdataaccess.sc.egov.usda.gov | Map units, components, horizons | Yearly | Public, credit USDA-NRCS |
| USGS Water Data | Not checked | Well levels | Daily or periodic | Public domain; recent values provisional |
| Iowa Environmental Mesonet | Not checked | Radar rain at a point | Hourly and daily | Open, credit required |
| PRISM through ACIS | Not checked | Monthly and annual rain, normals | Monthly | Free with citation |
| US Drought Monitor | ndmcgeodata.unl.edu (map) | Drought by county | Weekly, Thursday | Free with the stated credit line |
| FEMA NFHL | hazards.fema.gov | Flood zone | As maps change | Public domain |
| FDEP | ca.dep.state.fl.us | Basin plans, springs, impaired waters | As plans change | Florida public records |
| NRCS SCAN | Not checked | Soil moisture at three checking sites | Not stated | Not stated |
| OpenFreeMap | tiles.openfreemap.org | Street map | n/a | OpenStreetMap licence, credit required |

"Not checked" means the exact address was not recorded. Look it up in the provider's documentation.

## Adapter rules

1. One adapter per provider. Only the adapter knows the provider's format.
2. Convert to metric at the edge and write each conversion into `notes`.
3. Attach provenance to every result: source, URL, time, licence, attribution, cache age and content hash.
4. Keep missing values as null.
5. If a provider fails, return an `error` section and let the others load.

## Conversions noted on the site

- Temperature: (F - 32) x 5/9. Rain: inches x 25.4. Wind: mph x 0.44704.
- Solar: daily mean W/m2 x 0.0864 gives MJ/m2 per day.
- Wind is measured at 10 m and must be adjusted to 2 m for FAO-56.
- Daily radar rain uses US Central calendar days; station rain uses local days.
""")
print(len(F), "features written")
