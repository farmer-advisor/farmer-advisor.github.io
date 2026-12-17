import type { SoilData } from '../../domain/types';
import { useSettings } from '../../lib/settings';
import { KindBadge } from '../common/KindBadge';
import { Statements } from '../common/Statements';

/** Finnish soils are described by the texture class from the farm's soil test, so the tab shows that class
 * and how much water it holds, with the full class table for comparison. */
export function SoilTab({ data }: { data: SoilData }) {
  const { fmt } = useSettings();
  const sc = data.soilClass;
  return (
    <div className="stack">
      {sc && data.rootZone ? <section className="card stack"><KindBadge kind="mapped" /><h2>{sc.label} ({sc.nameFi}, {sc.code})</h2>
        <dl><dt>Field capacity</dt><dd className="num">{sc.fieldCapacityPctVol}% by volume</dd><dt>Wilting point</dt><dd className="num">{sc.wiltingPointPctVol}% by volume</dd>
          <dt>Runoff group</dt><dd>{sc.hydrologicGroup}</dd>
          <dt>Root-zone water</dt><dd className="num">{fmt.depth(data.rootZone.availableWaterMm.rep)} in the top {data.rootZone.depthCm} cm (range {fmt.depth(data.rootZone.availableWaterMm.low)} to {fmt.depth(data.rootZone.availableWaterMm.high)})</dd></dl></section>
        : <p className="alert">No soil class is known at this point. Your soil test report (viljavuustutkimus) names it; choose it in the Irrigation Advisor.</p>}
      <details><summary>All soil texture classes</summary><div className="table-wrap"><table>
        <thead><tr><th>Class</th><th>Finnish</th><th>Code</th><th>Available water (mm per m)</th></tr></thead>
        <tbody>{data.classes.map((c) => <tr key={c.id} className={c.id === sc?.id ? 'num selected' : 'num'}><td>{c.label}</td><td>{c.nameFi}</td><td>{c.code}</td><td>{c.awcMmPerM}</td></tr>)}</tbody></table></div></details>
      <Statements items={data.statements} />
    </div>
  );
}
