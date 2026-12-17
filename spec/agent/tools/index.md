# Tool index

Each tool has its own file. Start with the five marked **first**.

| Tool | Group | Purpose | Changes data | Starter |
|---|---|---|---|---|
| [`get_sabal_capabilities`](01-get-sabal-capabilities.md) | Look up | States what the system supports and what it will refuse. | No | `GET /api/app-info`, extended with limits |
| [`search_location`](02-search-location.md) **first** | Look up | Turns a place name, ZIP code or address into coordinates. | No | Built: `agent/tools/location.py` |
| [`get_field_environment`](03-get-field-environment.md) **first** | Look up | Gives one overview of a point. | No | Built: `agent/tools/overview.py` |
| [`get_field_soil_profile`](04-get-field-soil-profile.md) | Look up | Returns mapped soil for a point or a field boundary. | No | `GET /api/explorer/soil`; boundary input is not built |
| [`get_weather_conditions`](05-get-weather-conditions.md) | Look up | Returns recent weather and the 7-day forecast. | No | `GET /api/explorer/weather` and `/forecast` |
| [`get_groundwater_context`](06-get-groundwater-context.md) | Look up | Describes monitoring wells near a point. | No | `GET /api/explorer/groundwater` |
| [`get_reference_et`](07-get-reference-et.md) | Look up | Returns daily reference evapotranspiration (ET). | No | `evapotranspiration.reference_et` |
| [`save_field_context`](08-save-field-context.md) | Remember | Stores a confirmed field so later questions can reuse it. | Yes | Not built. Needs a fields table and token signing |
| [`log_field_record`](09-log-field-record.md) | Remember | Stores something that happened in the field. | Yes | Validation exists in `domain.FieldEvent`; storage is not built |
| [`generate_irrigation_advice`](10-generate-irrigation-advice.md) **first** | Decide | Says whether to irrigate today, how much and for how long. | No | Built: `agent/tools/advice.py` |
| [`simulate_soil_water`](11-simulate-soil-water.md) | Decide | Shows the day-by-day water balance. | No | `advisor.prepare` returns past days; add runoff and drainage |
| [`optimize_irrigation_schedule`](12-optimize-irrigation-schedule.md) | Decide | Plans irrigation over the forecast. | No | `planner.plan`; the comparison is not built |
| [`run_uncertainty_analysis`](13-run-uncertainty-analysis.md) | Decide | Tests the plan against many possible futures. | No | `ensemble.run` and `ensemble.drivers` |
| [`compare_irrigation_scenarios`](14-compare-irrigation-scenarios.md) **first** | Decide | Compares one change with the recommended plan. | No | Built: `agent/tools/scenarios.py` |
| [`explain_scientific_result`](15-explain-scientific-result.md) **first** | Explain | Shows how a saved result was made. | No | Built: `agent/tools/receipt.py` |
| [`get_validation_performance`](16-get-validation-performance.md) | Explain | Reports how earlier forecasts compared with sensors. | No | Not built. See `../features/21-methods-checkplot.md` |
| [`subscribe_freeze_alert`](17-subscribe-freeze-alert.md) | Act | Subscribes a contact to cold-night alerts for one point. | Yes | Not built. Needs a message provider and a stop link |
| [`get_crop_guidance`](19-get-crop-guidance.md) | Look up | Finnish crop calendar, pests, active rules and cases, with sources. | No | Built: `agent/tools/crop_knowledge.py` |
| [`check_fertiliser_plan`](20-check-fertiliser-plan.md) | Decide | Checks a planned fertiliser or manure application against the Nitrates Decree. | No | Built: `agent/tools/crop_knowledge.py` |
