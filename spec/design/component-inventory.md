# Component inventory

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
