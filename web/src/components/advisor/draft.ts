import type { FieldConfig, FieldEvent } from '../../domain/types';

/** Form values stay as text until they are checked. */
export interface Draft {
  name: string; lat: string; lon: string; area: string; soilClass: string; waterTable: 'unsure' | 'no' | 'yes'; awc: string; rootDepth: string;
  crop: FieldConfig['crop']; planted: string; ends: string;
  system: string; rate: string; efficiency: string; hours: string; shortest: string; blocked: number[]; mulch: 'none' | 'plastic'; wetted: string;
  unit: 'in' | 'mm'; events: FieldEvent[];
}
export const EMPTY: Draft = {
  name: '', lat: '', lon: '', area: '', soilClass: '', waterTable: 'unsure', awc: '', rootDepth: '', crop: 'potato', planted: '', ends: '',
  system: 'drip', rate: '', efficiency: '', hours: '', shortest: '', blocked: [], mulch: 'none', wetted: '', unit: 'mm', events: [],
};
export type Errors = Partial<Record<keyof Draft, string>>;
export const STEP_FIELDS: (keyof Draft)[][] = [
  ['lat', 'lon', 'area', 'soilClass', 'waterTable', 'awc', 'rootDepth'], ['planted', 'ends'], ['system', 'rate', 'efficiency', 'hours', 'shortest', 'wetted'], ['events'], []];

const num = (s: string) => (s.trim() === '' ? undefined : Number(s));

export function validate(d: Draft): Errors {
  const e: Errors = {};
  const range = (key: 'lat' | 'lon' | 'area' | 'awc' | 'rootDepth' | 'rate' | 'efficiency' | 'hours' | 'shortest' | 'wetted', lo: number, hi: number, o: { required?: boolean; above?: boolean } = {}) => {
    const v = num(d[key]);
    if (v === undefined) { if (o.required) e[key] = 'Enter a value.'; return; }
    if (Number.isNaN(v) || v > hi || (o.above ? v <= lo : v < lo)) e[key] = `Enter a number ${o.above ? 'above' : 'from'} ${lo} ${o.above ? 'and up' : ''} to ${hi}.`;
  };
  range('lat', -90, 90, { required: true }); range('lon', -180, 180, { required: true });
  range('area', 0, 10000, { above: true }); range('awc', 0, 1, { above: true }); range('rootDepth', 0, 2000, { above: true });
  range('rate', 0, 200, { above: true }); range('efficiency', 30, 100); range('hours', 0, 24, { above: true }); range('shortest', 0, 720); range('wetted', 5, 100);
  if (d.waterTable === 'yes') e.waterTable = 'Fields with a shallow water table are not supported.';
  if (!d.planted) e.planted = 'Choose the planting date.';
  if (d.ends && d.planted && d.ends <= d.planted) e.ends = 'The end date must be after planting.';
  if (d.system === 'subsurface_drainage') e.system = 'Controlled drainage is not supported yet.';
  if (!d.events.some((x) => x.kind === 'wetted' || x.kind === 'soil_moisture')) e.events = 'Add a soil-moisture reading or a day the soil was thoroughly wet.';
  return e;
}

export function toRequest(d: Draft): { config: FieldConfig; events: FieldEvent[] } {
  const rate = num(d.rate), awc = num(d.awc), root = num(d.rootDepth);
  return {
    events: d.events,
    config: {
      name: d.name.trim() || undefined, location: { lat: Number(d.lat), lon: Number(d.lon) }, areaHa: num(d.area), crop: d.crop, plantingDate: d.planted,
      expectedEndDate: d.ends || undefined,
      irrigation: { system: d.system, applicationRate: rate === undefined ? undefined : { value: rate, unit: `${d.unit}/h` as 'in/h' | 'mm/h' }, efficiencyPct: num(d.efficiency),
        maxHoursPerDay: num(d.hours), minEventMinutes: num(d.shortest), blockedWeekdays: d.blocked, mulch: d.mulch, wettedPct: num(d.wetted) },
      soil: { soilClass: d.soilClass || undefined, availableWater: awc === undefined ? undefined : { value: awc, unit: 'in/in' }, rootDepth: root === undefined ? undefined : { value: root, unit: d.unit },
        shallowWaterTable: d.waterTable === 'unsure' ? undefined : d.waterTable === 'yes' },
    },
  };
}
