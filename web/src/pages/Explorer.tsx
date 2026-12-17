import { Copy, Star } from 'lucide-react';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { DataSection } from '../components/common/DataSection';
import { Tabs } from '../components/common/Tabs';
import { ClimateTab, ContextTab, GroundwaterTab, SourcesTab } from '../components/explorer/ContextTabs';
import { ExportMenu } from '../components/explorer/ExportMenu';
import { SoilTab } from '../components/explorer/SoilTab';
import { SummaryTab } from '../components/explorer/SummaryTab';
import { WeatherTab } from '../components/explorer/WeatherTab';
import { MapView } from '../components/map/MapView';
import { LocationSearch } from '../components/search/LocationSearch';
import type { ClimateData, ContextData, ExplorerData, ForecastData, GroundwaterData, Point, Section, SoilData, WeatherData } from '../domain/types';
import { useApi, type Loaded } from '../lib/api';
import { isoDate, useStored } from '../lib/settings';

const TABS = [['summary', 'Summary'], ['soil', 'Soil'], ['weather', 'Weather'], ['groundwater', 'Groundwater'], ['context', 'Context'], ['climate', 'Climate'], ['sources', 'Sources']] as const;
export type TabId = (typeof TABS)[number][0];
export type Loads = { [K in keyof ExplorerData]: Loaded<Section<ExplorerData[K]>> };
const NO_WELLS: never[] = [];

function readPoint(params: URLSearchParams): Point | null {
  const lat = parseFloat(params.get('lat') ?? ''), lon = parseFloat(params.get('lon') ?? '');
  return Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lat, lon } : null;
}

export default function Explorer() {
  const [params, setParams] = useSearchParams();
  const point = readPoint(params);
  const tab = TABS.find((t) => t[0] === params.get('tab'))?.[0] ?? 'summary';
  const [days, setDays] = useState('30');
  const [radius, setRadius] = useState('25');
  const [saved, setSaved] = useStored<Point[]>('savedPoints', []);
  const [notice, setNotice] = useState('');

  const q = point && `lat=${point.lat}&lon=${point.lon}`;
  const ago = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return isoDate(d); };
  const load: Loads = {
    soil: useApi<Section<SoilData>>(q && `explorer/soil?${q}`),
    weather: useApi<Section<WeatherData>>(q && `explorer/weather?${q}&start=${ago(Number(days))}&end=${ago(1)}`),
    forecast: useApi<Section<ForecastData>>(q && `explorer/forecast?${q}`),
    groundwater: useApi<Section<GroundwaterData>>(q && `explorer/groundwater?${q}&radiusKm=${radius}`),
    context: useApi<Section<ContextData>>(q && `explorer/context?${q}`),
    climate: useApi<Section<ClimateData>>(q && `explorer/climate?${q}`),
  };
  const select = (p: Point) => setParams({ lat: p.lat.toFixed(5), lon: p.lon.toFixed(5), tab });
  const setTab = (t: TabId) => setParams((old) => { old.set('tab', t); return old; }, { replace: true });
  const same = (p: Point) => p.lat === point?.lat && p.lon === point?.lon;
  const isSaved = saved.some(same);
  const [wells, setWells] = useState<{ from?: unknown; sites: GroundwaterData['wells'][number]['site'][] }>({ sites: NO_WELLS });
  if (load.groundwater.data && wells.from !== load.groundwater.data) {
    setWells({ from: load.groundwater.data, sites: load.groundwater.data.data?.wells.map((w) => w.site) ?? NO_WELLS });
  }

  return (
    <div className="explorer">
      <div className="map-side"><MapView point={point} wells={wells.sites} onSelect={select} /><div className="map-search"><LocationSearch onSelect={select} /></div></div>
      <div className="panel stack">
        {!point ? (
          <div className="stack"><h1>Choose a point</h1><p className="muted">Click the map or search for a place in Finland. Soil, weather, groundwater and climate for that point appear here.</p>
            <div><Link className="btn" to="/explore?lat=60.81000&lon=23.49000">Open the Jokioinen sample field</Link></div>
            {saved.length > 0 && <><h3>Saved points</h3><div className="saved-list">{saved.map((p) => <button key={`${p.lat},${p.lon}`} type="button" className="btn num" onClick={() => select(p)}>{p.lat.toFixed(4)}, {p.lon.toFixed(4)}</button>)}</div></>}</div>
        ) : (
          <>
            <div className="panel-head"><h1 className="num">{Math.abs(point.lat).toFixed(4)}° {point.lat >= 0 ? "N" : "S"}, {Math.abs(point.lon).toFixed(4)}° {point.lon >= 0 ? "E" : "W"}</h1>
              <div className="row no-print">
                <button type="button" className={`btn icon${isSaved ? ' primary' : ''}`} aria-pressed={isSaved} aria-label="Save this point" onClick={() => setSaved(isSaved ? saved.filter((p) => !same(p)) : [...saved, point])}><Star size={18} /></button>
                <button type="button" className="btn icon" aria-label="Copy coordinates" onClick={() => navigator.clipboard.writeText(`${point.lat}, ${point.lon}`).then(() => setNotice('Coordinates copied.'), () => setNotice('Copying is blocked in this browser.'))}><Copy size={18} /></button>
                <ExportMenu point={point} load={load} />
                <Link className="btn primary" to={`/advisor?lat=${point.lat}&lon=${point.lon}`}>Plan irrigation</Link>
              </div><span role="status" className="small">{notice}</span></div>
            <Tabs label="Details" value={tab} onChange={setTab} tabs={TABS.map(([id, label]) => ({ id, label }))}>
              {tab === 'summary' && <SummaryTab load={load} open={setTab} />}
              {tab === 'soil' && <DataSection name="soil" load={load.soil}>{(d) => <SoilTab data={d} />}</DataSection>}
              {tab === 'weather' && <WeatherTab weather={load.weather} forecast={load.forecast} days={days} setDays={setDays} />}
              {tab === 'groundwater' && <GroundwaterTab load={load.groundwater} radius={radius} setRadius={setRadius} />}
              {tab === 'context' && <DataSection name="context" load={load.context}>{(d) => <ContextTab data={d} />}</DataSection>}
              {tab === 'climate' && <DataSection name="climate" load={load.climate}>{(d) => <ClimateTab data={d} />}</DataSection>}
              {tab === 'sources' && <SourcesTab load={load} />}
            </Tabs>
          </>
        )}
      </div>
    </div>
  );
}
