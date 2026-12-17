import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { Advice } from '../../domain/types';
import { shortDate, useSettings } from '../../lib/settings';
import { ChartCard } from '../charts/ChartCard';
import type { BuildOption } from '../charts/EChart';
import { RootZoneGauge } from './RootZoneGauge';

const hours = (h: number | null) => {
  if (h == null) return 'n/a';
  const minutes = Math.round(h * 60);
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
};

function DecisionCard({ advice }: { advice: Advice }) {
  const { fmt } = useSettings();
  const d = advice.decision;
  const title = d.action === 'irrigate' ? `Irrigate ${fmt.depth(d.grossMm)} today` : d.action === 'skip' ? 'Skip irrigation today' : 'Watch the field today';
  return (
    <section className="card stack decision"><h2>{title}</h2>
      {d.action === 'irrigate' && <p className="lead">{d.durationHours == null ? 'Add your application rate to see a run time.' : `Run the system for about ${hours(d.durationHours)}.`}</p>}
      <p>{d.nextIrrigationDate ? `Next planned irrigation: ${shortDate(d.nextIrrigationDate)}.` : 'No irrigation is planned in the next 7 days if the forecast holds.'}</p>
      <p className="small muted">For today only. Calculate again tomorrow with new weather.</p>
      <div><Link to={`/receipts/${advice.receiptId}`}>Open the receipt</Link></div></section>
  );
}

export function ResultView({ advice }: { advice: Advice }) {
  const { fmt, units } = useSettings();
  const rows = useMemo(() => advice.days.map((d) => ({ ...d, v: fmt.depthValue(d.depletionMm), lo: d.p10 == null ? null : fmt.depthValue(d.p10), hi: d.p90 == null ? null : fmt.depthValue(d.p90) })), [advice, units]);
  const build = useMemo<BuildOption>(() => (c) => ({
    xAxis: { type: 'category', data: rows.map((r) => r.date.slice(5)) }, yAxis: { type: 'value', inverse: true, min: 0, name: fmt.depthUnit, nameLocation: 'start' },
    series: [
      { name: 'Low end', type: 'line', stack: 'range', data: rows.map((r) => r.lo), showSymbol: false, lineStyle: { opacity: 0 }, tooltip: { show: false }, color: 'transparent' },
      { name: '10th to 90th percentile', type: 'line', stack: 'range', data: rows.map((r) => (r.lo == null || r.hi == null ? null : r.hi - r.lo)), showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { color: c.model, opacity: 0.25 }, color: c.model, tooltip: { show: false } },
      { name: 'Water used', type: 'line', data: rows.map((r) => r.v), color: c.model, lineStyle: { width: 3 },
        markLine: { symbol: 'none', data: [{ yAxis: fmt.depthValue(advice.rootZone.rawMm) }], lineStyle: { color: c.stress, width: 2 }, label: { formatter: 'Stress', color: c.stress, position: 'insideEndTop' } } },
    ],
    legend: { top: 0, left: 0, data: ['Water used', '10th to 90th percentile'], textStyle: { color: c.text } },
  }), [rows, advice]);
  const u = advice.uncertainty;
  return (
    <div className="stack">
      <div className="two"><DecisionCard advice={advice} /><RootZoneGauge zone={advice.rootZone} /></div>
      <section className="card stack"><h3>7-day plan</h3><div className="table-wrap"><table><thead><tr><th>Day</th><th>Irrigation</th><th>Run time</th><th>Futures with stress</th></tr></thead>
        <tbody>{advice.plan.map((p, i) => <tr key={p.date} className="num"><td>{shortDate(p.date)}</td><td>{p.blocked ? 'Blocked' : p.grossMm ? fmt.depth(p.grossMm) : 'None'}</td><td>{p.grossMm ? hours(p.durationHours) : ''}</td><td>{(100 * u.stressByDay[i].share).toFixed(0)}%</td></tr>)}</tbody></table></div>
        <p className="small muted">{u.label}. Based on {u.members} simulated futures with the plan followed as shown.</p></section>
      <ChartCard title="Root-zone water use" summary="Water used since the root zone was full. Lower on the chart is drier." build={build} columns={['Date', 'Type', `Median (${fmt.depthUnit})`, '10th', '90th']} rows={rows.map((r) => [r.date, r.kind, r.v, r.lo, r.hi])} />
      <section className="card stack"><h3>What drives the uncertainty</h3>{u.drivers.map((x) => <div key={x.input}><div className="row between small"><span>{x.input}</span><span className="num">{(100 * x.share).toFixed(0)}%</span></div><div className="bar"><i style={{ width: `${100 * x.share}%`, background: 'var(--model)' }} /></div></div>)}</section>
      {advice.assumptions.length > 0 && <section><h3>Assumptions</h3><ul>{advice.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></section>}
    </div>
  );
}
