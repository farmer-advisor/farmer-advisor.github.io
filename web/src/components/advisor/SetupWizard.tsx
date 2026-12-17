import { useState, type FormEvent, type ReactNode } from 'react';
import { CROPS, SOIL_CLASSES } from '../../domain/types';
import { LocationSearch } from '../search/LocationSearch';
import { STEP_FIELDS, validate, type Draft } from './draft';
import { describe, RecordsEditor } from './RecordsEditor';

const STEPS = ['Location', 'Crop', 'System', 'Records', 'Review'];
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const DAYS_FI = DAYS;
const SYSTEMS: Record<string, string> = { drip: 'Drip', overhead_sprinkler: 'Sprinkler line', traveller_gun: 'Travelling gun', center_pivot: 'Centre pivot', subsurface_drainage: 'Controlled drainage (not supported)' };

interface Props { draft: Draft; onChange: (d: Draft) => void; onSubmit: () => void; onReset: () => void; busy: boolean }

export function SetupWizard({ draft: d, onChange, onSubmit, onReset, busy }: Props) {
  const [step, setStep] = useState(0);
  const [tried, setTried] = useState(false);
  const errors = validate(d);
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => onChange({ ...d, [k]: v });
  const go = (s: number) => { setStep(s); setTried(false); };
  const next = (e: FormEvent) => {
    e.preventDefault();
    if (step === 4) { if (!Object.keys(errors).length) onSubmit(); return; }
    if (STEP_FIELDS[step].some((k) => errors[k])) setTried(true); else go(step + 1);
  };
  const wrap = (k: keyof Draft, label: string, control: ReactNode, hint?: string) => (
    <label className="field" key={k}><span>{label}</span>{control}{hint && <small className="muted">{hint}</small>}{tried && errors[k] && <span className="err" role="alert">{errors[k]}</span>}</label>);
  type TextKey = { [K in keyof Draft]: Draft[K] extends string ? K : never }[keyof Draft];
  const text = (k: TextKey, label: string, hint?: string, type = 'text') =>
    wrap(k, label, <input type={type} inputMode={type === 'text' && k !== 'name' ? 'decimal' : undefined} value={d[k]} onChange={(e) => set(k, e.target.value as never)} />, hint);

  return (
    <form className="stack wizard" onSubmit={next} noValidate>
      <ol className="steps">{STEPS.map((s, i) => <li key={s} className={i < step ? 'done' : ''} aria-current={i === step ? 'step' : undefined}><b>{i + 1}</b> {s}</li>)}</ol>
      {step === 0 && <><h2>Where is the field?</h2><LocationSearch onSelect={(p) => onChange({ ...d, lat: String(p.lat), lon: String(p.lon) })} />
        <div className="form-grid">{text('lat', 'Latitude')}{text('lon', 'Longitude')}{text('name', 'Field name (optional)')}{text('area', 'Area in hectares (optional)')}
          {wrap('soilClass', 'Soil texture class (from your soil test)', <select value={d.soilClass} onChange={(e) => set('soilClass', e.target.value)}><option value="">Not known: use the soil map</option>{Object.entries(SOIL_CLASSES).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>, 'Viljavuustutkimus names it, for example HHt or AS')}
          {wrap('waterTable', 'Water table within 1 m?', <select value={d.waterTable} onChange={(e) => set('waterTable', e.target.value as Draft['waterTable'])}><option value="unsure">Not sure</option><option value="no">No</option><option value="yes">Yes</option></select>)}
          {text('awc', 'Measured available water (optional)', 'Fraction, for example 0.08')}{text('rootDepth', `Root depth in ${d.unit} (optional)`)}</div></>}
      {step === 1 && <><h2>What is growing?</h2><div className="form-grid">
        {wrap('crop', 'Crop', <select value={d.crop} onChange={(e) => set('crop', e.target.value as Draft['crop'])}>{Object.entries(CROPS).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>)}
        {text('planted', 'Planting or sowing date', undefined, 'date')}{text('ends', 'Last harvest (optional)', undefined, 'date')}</div></>}
      {step === 2 && <><h2>How do you irrigate?</h2><div className="form-grid">
        {wrap('system', 'System', <select value={d.system} onChange={(e) => set('system', e.target.value)}>{Object.entries(SYSTEMS).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>)}
        {text('rate', `Application rate in ${d.unit}/h (optional)`, 'Needed to calculate run time')}{text('efficiency', 'Efficiency in % (optional)')}{text('hours', 'Most hours per day (optional)')}{text('shortest', 'Shortest run in minutes (optional)')}
        {wrap('mulch', 'Mulch', <select value={d.mulch} onChange={(e) => set('mulch', e.target.value as Draft['mulch'])}><option value="none">None</option><option value="plastic">Plastic</option></select>)}</div>
        <fieldset className="row"><legend>Days you cannot irrigate</legend>{DAYS_FI.map((n, i) => <label key={n} className="row"><input type="checkbox" checked={d.blocked.includes(i)} onChange={() => set('blocked', d.blocked.includes(i) ? d.blocked.filter((x) => x !== i) : [...d.blocked, i])} />{n}</label>)}</fieldset></>}
      {step === 3 && <><h2>What has happened in the field?</h2><p>Add only confirmed events. One must show how wet the soil was.</p>
        <RecordsEditor events={d.events} unit={d.unit} onChange={(e) => set('events', e)} />{tried && errors.events && <p className="alert error" role="alert">{errors.events}</p>}</>}
      {step === 4 && <><h2>Check your setup</h2><dl className="card">
        <dt>Location</dt><dd className="num">{d.lat}, {d.lon} <button type="button" className="btn" onClick={() => go(0)}>Edit location</button></dd>
        <dt>Crop</dt><dd>{CROPS[d.crop]}, planted {d.planted || 'not set'} <button type="button" className="btn" onClick={() => go(1)}>Edit crop</button></dd>
        <dt>System</dt><dd>{SYSTEMS[d.system]}{d.rate && `, ${d.rate} ${d.unit}/h`} <button type="button" className="btn" onClick={() => go(2)}>Edit system</button></dd>
        <dt>Records</dt><dd>{d.events.map(describe).join('; ') || 'None'} <button type="button" className="btn" onClick={() => go(3)}>Edit records</button></dd></dl>
        {Object.values(errors).map((m) => <p className="alert" key={m}>{m}</p>)}</>}
      <div className="row between wizard-nav"><button type="button" className="btn" onClick={() => { onReset(); go(0); }}>Start over</button>
        <div className="row">{step > 0 && <button type="button" className="btn" onClick={() => go(step - 1)}>Back</button>}
          <button className="btn primary" disabled={busy || (step === 4 && Object.keys(errors).length > 0)}>{step === 4 ? (busy ? 'Calculating…' : 'Get recommendation') : 'Continue'}</button></div></div>
    </form>
  );
}
