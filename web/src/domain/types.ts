export type Kind = 'observed' | 'estimated' | 'derived' | 'forecast' | 'modeled' | 'mapped' | 'interpretation';
export interface Statement { id: string; text: string; kind: Kind; basis: string }
export interface Provenance {
  source: string; dataset: string; url: string; retrievedAt: string; license: string; attribution: string;
  cache: { hit: boolean; ageSeconds: number }; contentHash?: string; notes: string[];
}
export interface Section<T> {
  status: 'ok' | 'partial' | 'no_data' | 'out_of_coverage' | 'error';
  data: T | null; warnings: { code: string; message: string }[]; provenance: Provenance[]; generatedAt: string;
}
export interface Point { lat: number; lon: number }
export interface Place extends Point { label: string; kind: string }
export interface Station extends Point {
  network: string; id: string; name: string; distanceKm?: number; representativeness?: { level: string };
}
export interface Series { id: string; label: string; unit: string; kind: Kind; points: { t: string; v: number | null }[] }
export interface Horizon {
  name: string; topCm: number; bottomCm: number; texture: string; sandPct: number | null; siltPct: number | null;
  clayPct: number | null; ph: number | null; awcCmCm: { low: number | null; rep: number | null; high: number | null };
}
export interface SoilClassInfo { id: string; label: string; nameFi: string; code: string; awcMmPerM: number }
export interface SoilData {
  soilClass: (SoilClassInfo & { fieldCapacityPctVol: number; wiltingPointPctVol: number; hydrologicGroup: string }) | null;
  rootZone: { depthCm: number; limitedBy: string | null; availableWaterMm: { low: number; rep: number; high: number } } | null;
  classes: SoilClassInfo[]; statements: Statement[];
}
export interface WeatherData {
  stations: Station[]; primaryStation: Station; period: { start: string; end: string }; daily: Series[];
  totals: { rainMm: number; etoFao56Mm: number; daysWithData: number; daysInPeriod: number };
  season: { effectiveTemperatureSumDegC: number; baseC: number; thermalGrowingSeasonStart: string | null };
  statements: Statement[];
}
export interface ForecastDay { date: string; tMaxC: number; tMinC: number; popPct: number | null; qpfMm: number; fretMm: number | null }
export interface FrostNight { date: string; tMinC: number; level: 'damaging' | 'likely' | 'possible' }
export interface ForecastData { issuedAt: string; alerts: { headline?: string }[]; frost: FrostNight[]; days: ForecastDay[]; statements: Statement[] }
export interface Well {
  site: Station; wellDepthM: number; aquifer: string; change30dM: number; series: Series;
  latest: { date: string; depthToWaterM: number; approval: string };
}
export interface GroundwaterData { searchRadiusKm: number; wells: Well[]; statements: Statement[] }
export interface ContextData {
  groundwaterArea: { inside: boolean; name: string | null; class: string | null }; natura2000: { inside: boolean; name: string | null };
  floodRisk: { inside: boolean; returnPeriodYears: number | null };
  drought: { date: string; soilMoistureAnomaly: number; level: string }; statements: Statement[];
}
export interface ClimateData {
  monthly: { month: number; normalMm: number; thisYearMm: number | null; lastYearMm: number }[];
  yearToDate: { thisYearMm: number; normalMm: number; pctOfNormal: number | null }; statements: Statement[];
}
export interface ExplorerData {
  soil: SoilData; weather: WeatherData; forecast: ForecastData; groundwater: GroundwaterData; context: ContextData; climate: ClimateData;
}

export interface Depth { value: number; unit: 'in' | 'mm' }
export interface FieldConfig {
  name?: string; location: Point; crop: CropId; plantingDate: string; expectedEndDate?: string; areaHa?: number;
  irrigation: {
    system: string; applicationRate?: { value: number; unit: 'in/h' | 'mm/h' }; efficiencyPct?: number; maxHoursPerDay?: number;
    minEventMinutes?: number; blockedWeekdays: number[]; mulch: 'none' | 'plastic'; wettedPct?: number;
  };
  soil: { soilClass?: string; rootDepth?: Depth; availableWater?: { value: number; unit: 'in/in' }; shallowWaterTable?: boolean };
}
export type CropId = 'potato' | 'strawberry' | 'carrot' | 'onion' | 'cabbage' | 'spring_barley' | 'spring_wheat' | 'oats';
export const CROPS: Record<CropId, string> = {
  potato: 'Potato', strawberry: 'Strawberry', carrot: 'Carrot', onion: 'Onion', cabbage: 'Cabbage',
  spring_barley: 'Spring barley', spring_wheat: 'Spring wheat', oats: 'Oats',
};
/** Texture classes from the Finnish soil fertility test (viljavuustutkimus). Mirrors engine/fieldwater/soils.py. */
export const SOIL_CLASSES: Record<string, string> = {
  sand: 'Sand (Hk)', coarse_fine_sand: 'Coarse fine sand (KHt)', fine_fine_sand: 'Fine fine sand (HHt)', silt: 'Silt (Hs)',
  clay_silt: 'Silty clay (HsS)', clay: 'Clay (AS)', moraine: 'Till, moraine (Mr)', mull: 'Mull (Mm)', peat: 'Peat (Tvs)',
};
export type FieldEvent =
  | { kind: 'irrigation'; date: string; depth?: Depth; durationHours?: number }
  | { kind: 'rain'; date: string; depth: Depth }
  | { kind: 'soil_moisture'; date: string; vwcPct: number; depth: Depth }
  | { kind: 'wetted'; date: string };
export interface Advice {
  status: 'ok'; receiptId: string; assumptions: string[];
  decision: { action: 'irrigate' | 'skip' | 'monitor'; netMm: number; grossMm: number; durationHours: number | null; nextIrrigationDate: string | null };
  rootZone: { date: string; depletionMm: number; tawMm: number; rawMm: number; percentAvailable: number };
  plan: { date: string; blocked: boolean; netMm: number; grossMm: number; durationHours: number | null }[];
  days: { date: string; kind: 'modeled' | 'forecast'; depletionMm: number; p10?: number; p90?: number; rainMm: number; irrigationMm: number; etcMm: number }[];
  uncertainty: { members: number; label: string; stressByDay: { date: string; share: number }[]; drivers: { input: string; share: number }[] };
}
export type AdviceResponse = Advice
  | { status: 'needs_input'; missingInputs: { field: string; message: string }[] } | { status: 'refused'; message: string };
export interface ScenarioResult {
  kind: string; label: string; waterAppliedMm: number; waterSavedMm: number; stressDaysMean: number; stressDaysMedian: number; lowestKsMedian: number; drainageMmMedian: number;
}
export interface Receipt {
  intact: boolean; sha256: string;
  body: { id: string; createdAt: string; engine: string; inputs: unknown; result: unknown; methods: string[]; sources: Provenance[] };
}
export interface MapLayer {
  id: string; name: string; group: string; url: string; tileSize: number; minZoom: number; defaultOpacity: number; attribution: string; caveat: string;
}
