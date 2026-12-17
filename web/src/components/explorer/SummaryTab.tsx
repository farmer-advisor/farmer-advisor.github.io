import type { ReactNode } from 'react';
import type { Section } from '../../domain/types';
import type { Loaded } from '../../lib/api';
import { useSettings } from '../../lib/settings';
import type { Loads, TabId } from '../../pages/Explorer';
import { DataSection } from '../common/DataSection';
import { StatCard } from '../common/StatCard';

export function SummaryTab({ load, open }: { load: Loads; open: (t: TabId) => void }) {
  const { fmt } = useSettings();
  function part<T>(name: string, l: Loaded<Section<T>>, view: (d: T) => ReactNode) {
    return <DataSection name={name} load={l}>{view}</DataSection>;
  }
  if (load.soil.data?.status === 'out_of_coverage') return <DataSection name="summary" load={load.soil}>{() => null}</DataSection>;
  return (
    <div className="tiles">
      {part('soil', load.soil, (d) => <>
        <StatCard label="Soil class" value={d.soilClass?.label ?? 'Not known'} note={d.soilClass ? `${d.soilClass.nameFi} (${d.soilClass.code})` : 'Use your soil test result'} kind="mapped" onOpen={() => open('soil')} />
        {d.rootZone && <StatCard label="Water the root zone holds" value={fmt.depth(d.rootZone.availableWaterMm.rep)} note={`Top ${d.rootZone.depthCm} cm`} kind="mapped" onOpen={() => open('soil')} />}</>)}
      {part('weather', load.weather, (d) => <>
        <StatCard label={`Rain, last ${d.totals.daysInPeriod} days`} value={fmt.depth(d.totals.rainMm)} note={d.primaryStation.name} kind="observed" onOpen={() => open('weather')} />
        <StatCard label={`Reference ET, last ${d.totals.daysInPeriod} days`} value={fmt.depth(d.totals.etoFao56Mm)} note="FAO-56" kind="derived" onOpen={() => open('weather')} />
        <StatCard label="Effective temperature sum" value={`${d.season.effectiveTemperatureSumDegC} °C days`} note="Since 1 January, above 5 °C" kind="derived" onOpen={() => open('weather')} /></>)}
      {part('forecast', load.forecast, (d) => <>
        <StatCard label={`Expected rain, next ${d.days.length} days`} value={fmt.depth(d.days.reduce((s, x) => s + x.qpfMm, 0))} kind="forecast" onOpen={() => open('weather')} />
        <StatCard label="Frost nights in the forecast" value={String(d.frost.length)} note={d.frost[0] ? `First: ${d.frost[0].date}` : 'None'} kind="forecast" onOpen={() => open('weather')} /></>)}
      {part('groundwater', load.groundwater, (d) => <StatCard label="Depth to water, nearest tube" value={d.wells[0] ? fmt.length(d.wells[0].latest.depthToWaterM) : 'No wells'} note={d.wells[0]?.site.name} kind="observed" onOpen={() => open('groundwater')} />)}
      {part('context', load.context, (d) => <StatCard label="Drought level" value={d.drought.level} note={`Soil moisture anomaly ${d.drought.soilMoistureAnomaly}`} kind="mapped" onOpen={() => open('context')} />)}
      {part('climate', load.climate, (d) => <StatCard label="Rain this year against normal" value={d.yearToDate.pctOfNormal == null ? 'n/a' : `${d.yearToDate.pctOfNormal}%`} kind="derived" onOpen={() => open('climate')} />)}
    </div>
  );
}
