import { useMemo } from 'react';
import type { ClimateData, ContextData, GroundwaterData, Section, Well } from '../../domain/types';
import type { Loaded } from '../../lib/api';
import { useSettings } from '../../lib/settings';
import type { Loads } from '../../pages/Explorer';
import { ChartCard } from '../charts/ChartCard';
import type { BuildOption } from '../charts/EChart';
import { DataSection } from '../common/DataSection';
import { Segmented } from '../common/Segmented';
import { StatCard } from '../common/StatCard';
import { Statements } from '../common/Statements';

function WellCard({ well }: { well: Well }) {
  const { fmt, units } = useSettings();
  const build = useMemo<BuildOption>(() => (c) => ({
    xAxis: { type: 'category', data: well.series.points.map((p) => p.t) }, yAxis: { type: 'value', inverse: true, scale: true, name: fmt.lengthUnit, nameLocation: 'start' },
    series: [{ name: 'Depth to water', type: 'line', showSymbol: false, color: c.rain, data: well.series.points.map((p) => (p.v == null ? null : fmt.lengthValue(p.v))) }],
  }), [well, units]);
  const change = well.change30dM;
  return (
    <section className="stack">
      <div className="card"><h3>{well.site.name}</h3><p>{fmt.distance(well.site.distanceKm)} away · {well.aquifer} · {fmt.length(well.wellDepthM)} deep</p>
        <p><strong className="num">{fmt.length(well.latest.depthToWaterM)}</strong> below land surface on {well.latest.date} ({well.latest.approval})</p>
        <p>{change === 0 ? 'No change' : `Water level ${change > 0 ? 'fell' : 'rose'} ${fmt.length(Math.abs(change))}`} in 30 days</p></div>
      <ChartCard title={`Depth to water, ${well.site.name}`} summary="Deeper water is lower on the chart." build={build} columns={['Date', `Depth (${fmt.lengthUnit})`]} rows={well.series.points.map((p) => [p.t, p.v == null ? null : fmt.lengthValue(p.v)])} />
    </section>
  );
}

export function GroundwaterTab({ load, radius, setRadius }: { load: Loaded<Section<GroundwaterData>>; radius: string; setRadius: (r: string) => void }) {
  const { fmt } = useSettings();
  return (
    <div className="stack">
      <Segmented label="Search radius" value={radius} onChange={setRadius} options={['10', '25', '50'].map((r) => ({ value: r, label: fmt.distance(Number(r)) }))} />
      <p className="alert">A well shows the aquifer at the well. It is not the water table under your field.</p>
      <DataSection name="groundwater" load={load}>{(d) => <>{d.wells.length ? d.wells.map((w) => <WellCard key={w.site.id} well={w} />) : <p>No wells in this radius. Try a larger one.</p>}<Statements items={d.statements} /></>}</DataSection>
    </div>
  );
}

export const ContextTab = ({ data }: { data: ContextData }) => (
  <div className="stack"><div className="tiles">
    <StatCard label="Flood zone" value={data.floodZone.zone} note={data.floodZone.specialFloodHazardArea ? 'Inside a special flood hazard area' : 'Outside special flood hazard areas'} kind="mapped" />
    <StatCard label="Protected water area" value={data.protectedArea.inside ? data.protectedArea.name ?? 'Inside' : 'Not inside'} kind="mapped" /></div>
    <section className="card stack"><h3>Drought in {data.drought.area}</h3>
      {Object.entries(data.drought.categoriesPct).map(([k, v]) => <div className="drought num" key={k}><span>{k === 'none' ? 'None' : k}</span><div className="bar"><i style={{ width: `${v}%` }} /></div><span>{v}%</span></div>)}
      <p className="small muted">Map of {data.drought.mapDate}. Each D row is the share in that category or worse.</p></section>
    <Statements items={data.statements} /></div>
);

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export function ClimateTab({ data }: { data: ClimateData }) {
  const { fmt, units } = useSettings();
  const rows = useMemo(() => data.monthly.map((m) => [m.thisYearMm, m.lastYearMm, m.normalMm].map((v) => (v == null ? null : fmt.depthValue(v)))), [data, units]);
  const build = useMemo<BuildOption>(() => (c) => ({
    xAxis: { type: 'category', data: MONTHS }, yAxis: { type: 'value', name: fmt.depthUnit },
    series: [{ name: 'This year', type: 'bar', data: rows.map((r) => r[0]), color: c.rain }, { name: 'Last year', type: 'bar', data: rows.map((r) => r[1]), color: c.reference },
      { name: 'Normal', type: 'line', data: rows.map((r) => r[2]), color: c.et }],
  }), [rows]);
  return (
    <div className="stack"><div className="tiles">
      <StatCard label="Rain this year, full months" value={fmt.depth(data.yearToDate.thisYearMm)} kind="estimated" /><StatCard label="Normal, same months" value={fmt.depth(data.yearToDate.normalMm)} kind="derived" />
      <StatCard label="Percent of normal" value={data.yearToDate.pctOfNormal == null ? 'n/a' : `${data.yearToDate.pctOfNormal}%`} kind="derived" /></div>
      <ChartCard title="Monthly rain" summary="This year and last year against normal." build={build} columns={['Month', 'This year', 'Last year', 'Normal'].map((c, i) => (i ? `${c} (${fmt.depthUnit})` : c))} rows={rows.map((r, i) => [MONTHS[i], ...r])} />
      <Statements items={data.statements} /></div>
  );
}

export const SourcesTab = ({ load }: { load: Loads }) => (
  <div className="stack">{Object.entries(load).map(([name, l]) => (
    <section key={name} className="stack"><h3 style={{ textTransform: 'capitalize' }}>{name}</h3>
      {l.loading ? <p>Loading…</p> : l.data?.provenance.map((p, i) => (
        <dl key={i} className="card"><dt>Dataset</dt><dd>{p.dataset}</dd><dt>Address</dt><dd><a href={p.url} target="_blank" rel="noreferrer">{p.url}</a></dd>
          <dt>Retrieved</dt><dd>{new Date(p.retrievedAt).toLocaleString('en')}</dd><dt>Licence</dt><dd>{p.license}</dd><dt>Credit</dt><dd>{p.attribution}</dd></dl>
      )) ?? <p>{l.error ?? 'No sources.'}</p>}</section>
  ))}</div>
);
