// Field names observed in live responses on 2026-12-15. Values are not copied.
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
