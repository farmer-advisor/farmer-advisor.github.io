# Unified data layer

Code: `engine/data_sources/hub/`. Diagram: [data-layer.svg](data-layer.svg).

![Unified data layer](data-layer.svg)

## Why

The advisor draws on more than thirty services: Finnish institutes (FMI, GTK, Syke, MML, Ruokavirasto, Luke, Statistics Finland, Traficom, Fintraffic) and European ones (Copernicus, ECMWF, JRC, EEA, Eurostat, ISRIC). Each has its own format, limits, credentials and failure modes. Without one front door every route would repeat the same fallbacks, caches and error handling, and none would say clearly where a number came from.

Analogy: a hospital switchboard. A question is routed to the best specialist on duty; if the specialist is away the call goes to the next one; a second specialist can complete a file the first one left half-done; and the final report names who wrote each line.

## Domain model (model.py)

| Concept | Meaning |
|---|---|
| `Variable` | Something the advisor needs, independent of who measures it (`weather.daily`, `soil.class`, `context.areas`...). Has a shape (`daily_series`, `value`, `features`, `table`), a cache lifetime, the fields that may be filled from another source, and whether sample data may stand in for it in live mode. |
| `Query` | One question: variable, point, period, provider parameters. Points are snapped to about 100 m for the cache key. |
| `Capability` | One provider's offer to answer one variable: tier, kind (observed, forecast, reanalysis, modelled, mapped, statistic, sample), quality 0 to 1, coverage, credentials, readiness check, rate limit, cache lifetime, `slow`. |
| `Payload` | What a provider returns: data, provenance, warnings, meta (for example the station). |
| `Attempt` | One line of the trail: provider, outcome (ok, empty, error, skipped, cache, stale), reason, time, role (primary, fallback, fill). Tracebacks with `FIELD_DEBUG=1`. |
| `Answer` | The result: status (ok, partial, unavailable), data, primary provider and contributors, kind, confidence, flags, provenance, warnings, attempts. |

Confidence = provider quality x trust in the kind (observed 1.0, statistic 0.9, mapped 0.85, forecast 0.8, reanalysis 0.75, derived 0.7, modelled 0.6, sample 0). Fused series average the weakest source of each row; a stale copy loses 20 %, an incomplete answer 10 %. A provider may grade a single answer (GTK: 1:20 000 map 0.85, 1:200 000 map 0.7).

## Rules

1. Tier order: farm, national, European, global, sample. Within a tier, higher quality first.
2. A source that cannot run is skipped with a reason, never called: tier off, outside coverage, missing credentials, package or file, open circuit, no rate-limit token within 2 s.
3. Daily series: lower-ranked sources fill missing days and missing core fields (tmax, tmin, rain) and never overwrite. Each row has `src`, and `filled` per patched field. Slow sources (CDS requests) only fill gaps with `FIELD_FUSE_SLOW=1`.
4. Layered values (`context.areas`): each missing layer (groundwater area, Natura 2000, flood risk, acid sulfate soil, peat) may come from the next source; `meta.layerSources` names the source of each.
5. Sample data never patches real data. In live mode it stands in only for climate, groundwater, context, drought and place search, and the answer is flagged `sample` (or `partly_sample`) with a `not_connected` warning.
6. When every provider fails, a stale cached copy (up to 8 x its lifetime) is served and flagged `stale_cache`.
7. One broken provider or connector module never breaks an answer or the app start.

## Resilience (resilience.py)

- AnswerCache: LRU (2000 entries) with per-variable lifetimes (forecast 30 min, weather 3 h, soil 30 days...), deep copies in and out, optional disk copy in `FIELD_CACHE_DIR`.
- RateLimiter: token bucket per provider (FMI 600 per 5 min, Statistics Finland 30 per 10 s, SoilGrids 5 per min, Open-Meteo 500 per min).
- CircuitBreaker: three failures in a row rest a provider for 120 s; one trial call after that.
- Health: calls, errors, empty answers, skips by reason, average time, last error, circuit state, tokens left.

## Adding a source

In the connector's own module (`engine/data_sources/fi/*.py` or `eu/*.py`):

```python
from data_sources.hub import Capability, Payload, Tier, RateSpec, Variable, register_variable

def hub_capabilities():
    return [Capability("syke_gw", "groundwater.level", Tier.NATIONAL, "observed",
                       fetch=lambda q: Payload(data=..., provenance=[...]),
                       quality=0.9, rate=RateSpec(60, 60), docs="https://...")]
```

`fetch` receives a `Query` (`.lat .lon .start .end .param(name)`) and raises on failure. A declared capability replaces a built-in one with the same provider and variable.

## Using it

| Where | How |
|---|---|
| Python | `default_hub("live").get("weather.daily", lat, lon, start, end)` |
| API | `/api/data/sources`, `/api/data/health`, `/api/data/probe` (header `x-app-request: 1`), `/api/data/{variable}?lat=&lon=&start=&end=` |
| Explorer | soil, weather, forecast, groundwater, context, climate, parcel, drone zones, hydrology, yields, prices, road weather, terrain, property, lightning, soil station all ask the hub; each section has `quality` |
| Agent | `get_field_data`, `check_data_sources`; `get_field_environment` adds `dataQuality` per section and loads sections in parallel |
| CLI | `python -m data_sources.hub sources / probe / get <variable>` |
| Live check | `python scripts/check_data_hub.py [--full] [provider ...]` on a machine with internet; exit code 1 when a ready provider fails |

## Open points

- Groundwater level has no live connector yet (Syke's hydrology API has no groundwater set); sample data stands in and says so.
- Flood risk areas have no connector yet; the layer is filled from sample data and flagged `partly_sample`.
- FMI normals: the precipitation parameter name is assumed (PRA1M); `check_data_hub.py` reports the names FMI returns if it differs.
- Open-Meteo's free API is for non-commercial use only; a paid key (`OPENMETEO_API_KEY`) is needed for a commercial service.
