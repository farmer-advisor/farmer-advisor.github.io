import { useState } from 'react';
import type { SoilData } from '../../domain/types';
import { useSettings } from '../../lib/settings';
import { KindBadge } from '../common/KindBadge';
import { Statements } from '../common/Statements';
import { HorizonProfile } from './HorizonProfile';

export function SoilTab({ data }: { data: SoilData }) {
  const { fmt } = useSettings();
  const [index, setIndex] = useState(0);
  const unit = data.mapUnits[0];
  if (!unit) return <p className="alert">No soil is mapped at this point.</p>;
  const component = unit.components[index] ?? unit.components[0];
  const water = data.rootZone.availableWaterMm;
  const n = (v: number | null) => v ?? 'n/a';
  return (
    <div className="stack">
      <section className="card stack"><KindBadge kind="mapped" /><h2>{unit.name}</h2>
        <dl><dt>Drainage</dt><dd>{unit.drainageClass}</dd><dt>Hydrologic group</dt><dd>{unit.hydrologicGroup}</dd>
          <dt>Root-zone water</dt><dd className="num">{fmt.depth(water.rep)} (survey range {fmt.depth(water.low)} to {fmt.depth(water.high)})</dd></dl></section>
      <div className="table-wrap"><table><thead><tr><th>Soil</th><th>Share</th><th>Drainage</th><th>Profile</th></tr></thead>
        <tbody>{unit.components.map((c, i) => <tr key={c.name}><td>{c.name}</td><td>{c.pct}%</td><td>{c.drainageClass}</td>
          <td><button type="button" className="btn" aria-pressed={i === index} onClick={() => setIndex(i)}>{i === index ? 'Shown' : 'Show'}</button></td></tr>)}</tbody></table></div>
      {component && component.horizons.length > 0 && <section className="card stack"><h3>Layers of {component.name}</h3>
        <HorizonProfile horizons={component.horizons} rootDepthCm={data.rootZone.depthCm} />
        <details><summary>Show layer table</summary><div className="table-wrap"><table>
          <thead><tr><th>Layer</th><th>Depth (cm)</th><th>Sand, silt, clay (%)</th><th>pH</th><th>Available water</th></tr></thead>
          <tbody>{component.horizons.map((h) => <tr key={h.name} className="num"><td>{h.name}</td><td>{h.topCm} to {h.bottomCm}</td><td>{n(h.sandPct)}, {n(h.siltPct)}, {n(h.clayPct)}</td><td>{n(h.ph)}</td><td>{n(h.awcCmCm.rep)}</td></tr>)}</tbody></table></div></details></section>}
      <Statements items={data.statements} />
    </div>
  );
}
