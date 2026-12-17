import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { EMPTY, toRequest, type Draft } from '../components/advisor/draft';
import { ResultView } from '../components/advisor/ResultView';
import { ScenarioPanel } from '../components/advisor/ScenarioPanel';
import { SetupWizard } from '../components/advisor/SetupWizard';
import type { AdviceResponse } from '../domain/types';
import { post } from '../lib/api';
import { STATIC_MODE, SAMPLE_BASE } from '../lib/config';
import { useSettings, useStored } from '../lib/settings';

export default function Advisor() {
  const { units } = useSettings();
  const [params, setParams] = useSearchParams();
  const [draft, setDraft] = useStored<Draft>('advisorDraft', { ...EMPTY, unit: units === 'us' ? 'in' : 'mm' });
  const [result, setResult] = useState<AdviceResponse>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const lat = params.get('lat'), lon = params.get('lon');
  if (lat && lon && (draft.lat !== lat || draft.lon !== lon)) setDraft({ ...draft, lat, lon });
  const change = (d: Draft) => { if (lat) setParams({}, { replace: true }); setDraft(d); };

  const loadDemo = async () => {
    setError(''); setResult(undefined);
    try {
      const r = await fetch(`${SAMPLE_BASE}/advisor/demo-draft.json`);
      if (!r.ok) throw new Error(`demo-draft.json answered ${r.status}`);
      setParams({}, { replace: true }); setDraft({ ...EMPTY, ...((await r.json()) as Partial<Draft>) });
    } catch (e) { console.debug('[advisor] demo field failed', e); setError('Could not load the demo field. Reload the page and try again.'); }
  };
  const submit = async () => {
    setBusy(true); setError('');
    try { setResult(await post<AdviceResponse>('advisor/recommend', toRequest(draft))); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  if (result?.status === 'ok') {
    return <div className="page stack"><div className="row between result-head"><h1>{draft.name || 'Your field'}</h1>
      <div className="row no-print"><button type="button" className="btn" onClick={() => setResult(undefined)}>Edit setup</button><button type="button" className="btn" disabled={busy} onClick={submit}>Calculate again</button></div></div>
      {error && <p className="alert error" role="alert">{error}</p>}<ResultView advice={result} /><ScenarioPanel request={toRequest(draft)} /></div>;
  }
  return (
    <div className="page stack" style={{ maxWidth: 960, gap: 24 }}><div className="stack" style={{ gap: 8 }}><h1>Set up your field</h1><p className="muted">Five short steps. Your answers stay in this browser.</p></div>
      {STATIC_MODE && <div className="alert row between"><span>This online preview runs on sample data and can calculate one demo field.</span>
        <button type="button" className="btn primary" onClick={loadDemo}>Load the demo field</button></div>}
      <SetupWizard draft={draft} busy={busy} onChange={change} onSubmit={submit} onReset={() => { setParams({}, { replace: true }); setDraft({ ...EMPTY, unit: units === 'us' ? 'in' : 'mm' }); setResult(undefined); }} />
      {result?.status === 'needs_input' && result.missingInputs.map((m) => <p key={m.message} className="alert" role="alert">{m.message}</p>)}
      {result?.status === 'refused' && <p className="alert" role="alert">{result.message}</p>}
      {error && <p className="alert error" role="alert">{error}</p>}
    </div>
  );
}
