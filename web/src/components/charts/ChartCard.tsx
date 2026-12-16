import { Download } from 'lucide-react';
import { saveCsv } from '../../lib/export';
import { EChart, type BuildOption } from './EChart';

interface Props { title: string; summary: string; build: BuildOption; columns: string[]; rows: (string | number | null | undefined)[][]; note?: string }

/** A chart with a text summary, a table view and a CSV download. Memoize `build` in the caller. */
export function ChartCard({ title, summary, build, columns, rows, note }: Props) {
  const shown = (v: string | number | null | undefined) => (v == null ? 'n/a' : typeof v === 'number' ? Number(v.toFixed(2)) : v);
  return (
    <section className="card stack">
      <div className="row between"><h3>{title}</h3>
        <button type="button" className="btn icon no-print" aria-label={`Download ${title} as CSV`}
          onClick={() => saveCsv(`${title.toLowerCase().replaceAll(/\W+/g, '-')}.csv`, columns, rows)}><Download size={18} /></button>
      </div>
      <EChart build={build} label={summary} />
      <p className="small muted">{summary}{note ? ` ${note}` : ''}</p>
      <details><summary>Show table</summary>
        <div className="table-wrap"><table>
          <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td className="num" key={j}>{shown(v)}</td>)}</tr>)}</tbody>
        </table></div>
      </details>
    </section>
  );
}
