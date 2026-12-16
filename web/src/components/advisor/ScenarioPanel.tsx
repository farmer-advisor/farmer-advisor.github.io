import { useState } from 'react';
import type { ScenarioResult } from '../../domain/types';
import { post } from '../../lib/api';
import { useSettings } from '../../lib/settings';

const PRESETS = [
  { kind: 'delay', days: 2, label: 'Wait 2 days' },
  { kind: 'scale_irrigation', factor: 0.75, label: 'Apply 25% less' },
  { kind: 'no_forecast_rain', label: 'No rain falls' },
];

export function ScenarioPanel({ request }: { request: object }) {
  const { fmt } = useSettings();
  const [rows, setRows] = useState<ScenarioResult[]>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true); setError('');
    try {
      const r = await post<{ status: string; results?: ScenarioResult[]; message?: string }>('advisor/scenarios', { ...request, scenarios: PRESETS });
      if (r.results) setRows(r.results); else setError(r.message ?? 'More setup information is needed.');
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <section className="card stack"><h3>What if…</h3>
      <div><button type="button" className="btn" disabled={busy} onClick={run}>{busy ? 'Comparing…' : 'Compare 3 scenarios'}</button></div>
      {error && <p className="alert error" role="alert">{error}</p>}
      {rows && <div className="table-wrap"><table><thead><tr><th>Scenario</th><th>Water applied</th><th>Water saved</th><th>Average stress days</th><th>Drainage</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.label} className="num"><td>{r.label}</td><td>{fmt.depth(r.waterAppliedMm)}</td><td>{fmt.depth(r.waterSavedMm)}</td><td>{r.stressDaysMean.toFixed(1)}</td><td>{fmt.depth(r.drainageMmMedian)}</td></tr>)}</tbody></table></div>}
      <p className="small muted">All rows use the same simulated weather. Drainage is a median.</p></section>
  );
}
