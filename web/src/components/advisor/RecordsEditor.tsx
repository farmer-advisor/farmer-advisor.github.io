import { Trash2 } from 'lucide-react';
import { useState } from 'react';
import type { FieldEvent } from '../../domain/types';
import { isoDate, shortDate } from '../../lib/settings';

const NAMES = { wetted: 'Soil thoroughly wet', irrigation: 'Irrigation applied', rain: 'Rain gauge reading', soil_moisture: 'Soil-moisture reading' };
type EventKind = keyof typeof NAMES;

export function describe(e: FieldEvent) {
  if (e.kind === 'wetted') return NAMES.wetted;
  if (e.kind === 'soil_moisture') return `Soil moisture ${e.vwcPct}% at ${e.depth.value} ${e.depth.unit}`;
  if (e.kind === 'rain') return `Rain ${e.depth.value} ${e.depth.unit}`;
  return `Irrigation ${e.depth ? `${e.depth.value} ${e.depth.unit}` : `for ${e.durationHours} h`}`;
}

export function RecordsEditor({ events, unit, onChange }: { events: FieldEvent[]; unit: 'in' | 'mm'; onChange: (e: FieldEvent[]) => void }) {
  const [kind, setKind] = useState<EventKind>('wetted');
  const [date, setDate] = useState('');
  const [mode, setMode] = useState<'depth' | 'time'>('depth');
  const [amount, setAmount] = useState('');
  const [sensor, setSensor] = useState('');
  const [error, setError] = useState('');
  const today = isoDate();

  const add = () => {
    const v = Number(amount), s = Number(sensor);
    if (!date || date > today) return setError('Choose a date that is not in the future.');
    if (kind !== 'wetted' && (!amount || !(v > 0))) return setError('Enter an amount above 0.');
    if (kind === 'soil_moisture' && (v > 70 || !(s > 0))) return setError('Enter moisture up to 70% and the sensor depth.');
    if (kind === 'irrigation' && mode === 'time' && v > 24) return setError('Run time is at most 24 hours.');
    if (events.length >= 200) return setError('A field can hold 200 records.');
    const depth = { value: v, unit };
    const event: FieldEvent = kind === 'wetted' ? { kind, date } : kind === 'rain' ? { kind, date, depth }
      : kind === 'soil_moisture' ? { kind, date, vwcPct: v, depth: { value: s, unit } } : mode === 'depth' ? { kind, date, depth } : { kind, date, durationHours: v };
    onChange([...events, event].sort((a, b) => a.date.localeCompare(b.date)));
    setAmount(''); setError('');
  };
  const label = kind === 'soil_moisture' ? 'Water content (%)' : kind === 'irrigation' && mode === 'time' ? 'Run time (hours)' : `Depth (${unit})`;
  return (
    <div className="stack">
      <div className="form-grid">
        <label className="field"><span>Record</span><select value={kind} onChange={(e) => setKind(e.target.value as EventKind)}>{Object.entries(NAMES).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
        <label className="field"><span>Date</span><input type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} /></label>
        {kind === 'irrigation' && <label className="field"><span>Recorded as</span><select value={mode} onChange={(e) => setMode(e.target.value as 'depth' | 'time')}><option value="depth">Depth</option><option value="time">Run time</option></select></label>}
        {kind !== 'wetted' && <label className="field"><span>{label}</span><input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></label>}
        {kind === 'soil_moisture' && <label className="field"><span>Sensor depth ({unit})</span><input inputMode="decimal" value={sensor} onChange={(e) => setSensor(e.target.value)} /></label>}
      </div>
      {error && <p className="alert error" role="alert">{error}</p>}
      <div><button type="button" className="btn" onClick={add}>Add record</button></div>
      {events.map((e, i) => <div className="row between card" key={i}><span>{shortDate(e.date)}: {describe(e)}</span>
        <button type="button" className="btn icon" aria-label={`Delete record of ${e.date}`} onClick={() => onChange(events.filter((_, j) => j !== i))}><Trash2 size={18} /></button></div>)}
    </div>
  );
}
