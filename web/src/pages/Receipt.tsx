import { useState } from 'react';
import { useParams } from 'react-router-dom';
import type { Receipt as ReceiptData } from '../domain/types';
import { useApi } from '../lib/api';

export default function Receipt() {
  const { id = '' } = useParams();
  const [copied, setCopied] = useState('');
  const { data, error, loading } = useApi<ReceiptData>(`receipts/${encodeURIComponent(id)}`);
  if (loading) return <div className="page"><div className="skeleton" /></div>;
  if (!data) return <div className="page stack"><h1>Receipt not available</h1><p>{error}</p><p className="muted">The starter keeps receipts only until the API restarts.</p></div>;
  const b = data.body;
  return (
    <div className="page stack"><h1>Receipt</h1>
      {data.intact ? <p className="alert">The stored record matches its seal.</p> : <p className="alert error" role="alert">The record does not match its seal. Do not rely on it.</p>}
      <dl className="card"><dt>Number</dt><dd>{b.id}</dd><dt>Created</dt><dd>{new Date(b.createdAt).toLocaleString('en')}</dd><dt>Engine</dt><dd>{b.engine}</dd>
        <dt>Methods</dt><dd>{b.methods.join(', ')}</dd><dt>Sources</dt><dd>{b.sources.map((s) => s.dataset).join(', ')}</dd><dt>SHA-256</dt><dd>{data.sha256}</dd></dl>
      <div className="row"><button type="button" className="btn" onClick={() => navigator.clipboard.writeText(location.href).then(() => setCopied('Link copied.'), () => setCopied('Copying is blocked in this browser.'))}>Copy link</button><span role="status">{copied}</span></div>
      <details><summary>Show JSON</summary><pre>{JSON.stringify(b, null, 2)}</pre></details></div>
  );
}
