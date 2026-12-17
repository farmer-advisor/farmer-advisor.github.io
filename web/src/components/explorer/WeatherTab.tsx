import { useMemo } from 'react';
import type { ForecastData, Section, WeatherData } from '../../domain/types';
import type { Loaded } from '../../lib/api';
import { useSettings } from '../../lib/settings';
import { ChartCard } from '../charts/ChartCard';
import type { BuildOption } from '../charts/EChart';
import { DataSection } from '../common/DataSection';
import { Segmented } from '../common/Segmented';
import { StatCard } from '../common/StatCard';
import { Statements } from '../common/Statements';
import { ForecastStrip } from './ForecastStrip';

function Charts({ data }: { data: WeatherData }) {
  const { fmt, units } = useSettings();
  const view = useMemo(() => {
    const get = (id: string) => data.daily.find((s) => s.id === id)?.points.map((p) => p.v) ?? [];
    const conv = (f: (v: number) => number) => (v: number | null) => (v == null ? null : f(v));
    const t = data.daily[0].points.map((p) => p.t);
    const rain = get('rain').map(conv(fmt.depthValue)), radar = get('radar').map(conv(fmt.depthValue)), et = get('et0').map(conv(fmt.depthValue));
    const high = get('tmax').map(conv(fmt.tempValue)), low = get('tmin').map(conv(fmt.tempValue));
    const running = (xs: (number | null)[]) => { let sum = 0; return xs.map((x) => (x == null ? null : (sum += x))); };
    const cumRain = running(rain), cumEt = running(et);
    const x = { type: 'category', data: t.map((d) => d.slice(5)) };
    const line = (name: string, values: (number | null)[], color: string, type = 'solid') =>
      ({ name, type: 'line', showSymbol: false, data: values, color, lineStyle: { color, type, width: 2 } });
    const depthAxis = { type: 'value', name: fmt.depthUnit };
    const rainChart: BuildOption = (c) => ({ xAxis: x, yAxis: depthAxis, series: [
      { name: 'Gauge', type: 'bar', data: rain, color: c.rain }, { name: 'Radar', type: 'bar', data: radar, color: c.reference }] });
    const tempChart: BuildOption = (c) => ({ xAxis: x, yAxis: { type: 'value', name: fmt.tempUnit, scale: true }, series: [line('High', high, c.stress), line('Low', low, c.rain)] });
    const cumChart: BuildOption = (c) => ({ xAxis: x, yAxis: depthAxis, series: [line('Rain', cumRain, c.rain), line('Reference ET', cumEt, c.et, 'dashed')] });
    return { t, rain, radar, et, high, low, cumRain, cumEt, rainChart, tempChart, cumChart };
  }, [data, units]);
  const u = fmt.depthUnit;
  const period = `${data.period.start} to ${data.period.end}`;
  return (
    <>
      <ChartCard title="Daily rain" summary={`Daily rain, ${period}.`} build={view.rainChart} columns={['Date', `Gauge (${u})`, `Radar (${u})`]} rows={view.t.map((d, i) => [d, view.rain[i], view.radar[i]])} note="The gauge is at the station; radar is for the chosen point." />
      <ChartCard title="Air temperature" summary={`Daily high and low, ${period}.`} build={view.tempChart} columns={['Date', `High (${fmt.tempUnit})`, `Low (${fmt.tempUnit})`]} rows={view.t.map((d, i) => [d, view.high[i], view.low[i]])} />
      <ChartCard title="Rain against water demand" summary={`Running totals, ${period}.`} build={view.cumChart} columns={['Date', `Daily ET (${u})`, `Rain so far (${u})`, `ET so far (${u})`]} rows={view.t.map((d, i) => [d, view.et[i], view.cumRain[i], view.cumEt[i]])} note="Reference ET is for grass, not your crop." />
    </>
  );
}

interface Props { weather: Loaded<Section<WeatherData>>; forecast: Loaded<Section<ForecastData>>; days: string; setDays: (d: string) => void }

export function WeatherTab({ weather, forecast, days, setDays }: Props) {
  const { fmt } = useSettings();
  return (
    <div className="stack">
      <Segmented label="Period" value={days} onChange={setDays} options={['7', '30', '90'].map((d) => ({ value: d, label: `${d} days` }))} />
      <DataSection name="weather" load={weather}>{(d) => <>
        <p>Nearest station: <strong>{d.primaryStation.name}</strong>, {fmt.distance(d.primaryStation.distanceKm)} away ({d.stations[0]?.representativeness?.level} match).</p>
        <div className="tiles">
          <StatCard label="Precipitation" value={fmt.depth(d.totals.rainMm)} kind="observed" /><StatCard label="Effective temperature sum" value={`${d.season.effectiveTemperatureSumDegC} °C days`} note={d.season.thermalGrowingSeasonStart ? `Growing season began ${d.season.thermalGrowingSeasonStart}` : "Growing season not begun"} kind="derived" />
          <StatCard label="Reference ET" value={fmt.depth(d.totals.etoFao56Mm)} kind="derived" /><StatCard label="Days with data" value={`${d.totals.daysWithData} of ${d.totals.daysInPeriod}`} /></div>
        <Charts data={d} /><Statements items={d.statements} /></>}</DataSection>
      <DataSection name="forecast" load={forecast}>{(d) => <ForecastStrip data={d} />}</DataSection>
    </div>
  );
}
