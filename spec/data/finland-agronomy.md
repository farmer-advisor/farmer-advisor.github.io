# Finnish agronomy knowledge base

The advisor needs to know Finnish farming, not only Finnish weather. This folder of data gives it that knowledge as checked, structured records, so the agent can answer "when do I sow barley in Kainuu?", "can I spread slurry on 5 November?" or "what should I look for in my oats this week?" and cite where each answer comes from.

Think of it as the agronomy shelf in a ProAgria adviser's office: the weather engine tells you *what the sky is doing*, this shelf tells you *what that means for this crop, in this zone, under these rules*.

![Finnish crop calendar](finland-crop-calendar.svg)

## Where things are

| File | Holds | Records |
|---|---|---|
| `engine/fieldwater/data/finland/sources.json` | Every source, with URL, access date and whether it was checked | 20 |
| `.../zones.json` | Growing zones I-VI: regions, variety-trial sites, latitude band, temperature sum, sowing delay | 6 |
| `.../crops.json` | Nine crops: names (fi, sv, en, Latin), EPPO code, zones, calendar, frost tolerance, N caps, 2024 output | 9 |
| `.../pests_diseases.json` | Pests and diseases with months, BBCH stages, favouring conditions and action | 13 |
| `.../regulations.json` | Nitrates Decree, EU spray records, CAP conditionality and Vipu deadlines, as machine-checkable rules | 17 |
| `.../thresholds.json` | Temperature-sum convention, frost levels, sowing soil temperatures, grain moisture | n/a |
| `.../case_studies.json` | Real Finnish cases: 2018 and 2021 droughts, 2024 harvest, Qvidja farm, Carbon Action, Colorado beetle | 6 |
| `engine/fieldwater/agronomy_fi.py` | Domain models, loader with cross-reference checks, queries and the fertiliser checker | |
| `agent/tools/crop_knowledge.py` | Agent tools `get_crop_guidance` and `check_fertiliser_plan` | 2 tools |

## Domain model

```
Source ◄──── cited by ──── Zone, Crop, PestDisease, Rule, Case
Zone (I-VI) ──suits──► Crop ◄──attacks── PestDisease
Crop ──calendar_zone_I + Zone.sowing_offset_days──► dated sowing and harvest windows
Rule ──yearly window (MM-DD, may wrap New Year)──► active on a date
Case ──crops, hazard──► evidence the agent can quote
```

`load()` refuses to start if any record names a source, crop or zone that does not exist, so a typo in a JSON file fails the tests instead of reaching a farmer. Set `FIELD_DEBUG=1` to log the failing file and record.

Crop ids match the engine's `evapotranspiration.CROPS` names (`spring_barley`, `oats`, `spring_wheat`, `potato`) through `engine_crop`; the test suite checks that link. Temperature sums are computed in `season.py`; this module only compares them with the crop's need (`ets_progress`).

## How sure each fact is

Each record carries `confidence`:

- **checked**: read from the cited source on 2026-12-17 (Nitrates Decree numbers, EU record rules, 2026 Vipu dates, Luke statistics, EPPO status, case facts).
- **estimate**: standard Finnish practice, used as a starting value (sowing and harvest windows, zone temperature-sum ranges, frost levels, pest timing). Replace with a dated ProAgria or Luke reference before production.
- **cited_not_checked**: a correct reference that was not re-read for this release (Directive 2009/128/EC, Regulation 1107/2009 Art. 67, certificate validity).

The case studies contain only numbers read from their sources.

## Key facts at a glance

- **Zones.** Official variety trials report zones I-V, with sites from Inkoo and Lieto (I) to Tervola (V). Zone VI is the far north where cereals are not reliable.
- **Temperature sum.** Base 5 C, counted from sowing to mid-September, because a crop not ripe by then is likely lost. 900 degree days is now common even in the north; 1100 is common only in the south (Peltonen-Sainio & Jauhiainen 2020).
- **Manure.** No spreading 1 November to 31 March, never on snow, frozen or saturated ground, nothing within 5 m of water, incorporate within 24 h, at most 170 kg/ha total manure N, at most 35 kg/ha soluble N from September (Decree 1250/2014).
- **Soluble N caps (mineral / organic soil).** Barley and oats 160/120, spring wheat 170/130, grass 250/210 kg/ha.
- **Spray records.** From 1 January 2026, electronic and machine-readable, with product, authorisation number, dose, parcel, EPPO crop code and BBCH stage; keep three years (EU 2023/564, 2025/2203, 1107/2009).
- **Subsidies.** Applied only in Vipu. In 2026 the deadline was 9 June, changes allowed to 1 October; at least 33% winter soil cover from 31 October to 31 December.

## Agent tools

- `get_crop_guidance(crop, zone | lat, on?)`: calendar, pests for the month, rules active on the date, cases and sources. See `spec/agent/tools/19-get-crop-guidance.md`.
- `check_fertiliser_plan(kind, on, crop, solubleNKgHa, ...)`: returns `allowed`, problems with legal references and notes. See `spec/agent/tools/20-check-fertiliser-plan.md`.

Neither tool ever names a pesticide product or dose; the agent must send users to the Tukes product register and the label.

## Updating

1. Edit the JSON, add any new source to `sources.json` with `accessed` and `status`.
2. Run `PYTHONPATH=engine:api:. pytest engine api agent`.
3. Rebuild the figure: `PYTHONPATH=engine python scripts/generators/build_fi_crop_calendar.py`.
4. Each spring, update `cap_main_application_*` from the new Peltotukien hakuopas.

## Gaps to fill next

- Soluble N caps for winter cereals, oilseeds and potato (Decree 1250/2014 s11(2) table).
- Variety-level maturity days per zone from the Luke VCU bulletin PDF.
- Disease thresholds from the Luke fungicide efficacy comparison and a ProAgria plant protection guide.
- A municipality-to-zone table, to replace the latitude-band guess.

## Sources

- Luke, Bulletin: VCU trials in Finland 2025. https://www.luke.fi/fi/documents/bulletin-vcu-trials-in-finland-2025
- Peltonen-Sainio P., Jauhiainen L. (2020). Large zonal and temporal shifts in crops and cultivars coincide with warmer growing seasons in Finland. Regional Environmental Change 20:89. https://doi.org/10.1007/s10113-020-01682-x
- Government Decree 1250/2014 (Nitrates Decree), English translation. https://www.finlex.fi/api/media/statute-foreign-language-translation/69666/mainPdf/main.pdf
- Commission Implementing Regulation (EU) 2023/564. https://eur-lex.europa.eu/eli/reg_impl/2023/564/oj and amendment (EU) 2025/2203. https://eur-lex.europa.eu/eli/reg_impl/2025/2203/oj/eng
- Ruokavirasto, Peltotukien hakuopas 2026. https://www.ruokavirasto.fi/globalassets/tuet/maatalous/oppaat/hakuoppaat/peltotukiopas/peltotukien-hakuopas-2026_koko-opas-2.4.2026.pdf
- Luke, Crop production 2024. https://www.luke.fi/en/statistics/crop-production-statistics/crop-production-2024
- Luke, Crop production statistics and quality of the grain harvest 2018. https://www.luke.fi/en/statistics/crop-production-statistics/crop-production-statistics-and-the-quality-of-the-grain-harvest-2018
- Luke, The 2021 cereal harvest was scarce. https://www.luke.fi/en/news/the-2021-cereal-harvest-was-scarce-the-lowest-barley-and-oat-yields-in-decades
- EPPO Global Database, Leptinotarsa decemlineata in Finland. https://gd.eppo.int/taxon/LPTNDE/distribution/FI
- BSAG, Case: Qvidja farm. https://www.bsag.fi/en/news/case-qvidja-farm
- ENRD, Carbon Action Finland (2019). https://ec.europa.eu/enrd/sites/default/files/template_4per1000_en_2019_spain_carbonaction_finland.pdf

The full list, with access dates, is in `sources.json`.
