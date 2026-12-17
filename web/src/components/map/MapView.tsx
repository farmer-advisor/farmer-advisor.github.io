import { Crosshair, Layers, LocateFixed, Pentagon, Satellite, Trash2 } from 'lucide-react';
import maplibregl, { type GeoJSONSource, type StyleSpecification } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useEffect, useRef, useState } from 'react';
import type { MapLayer, Point, Station } from '../../domain/types';
import { useApi } from '../../lib/api';
import { LayerPanel, type LayerState } from './LayerPanel';

const STREET = 'https://tiles.openfreemap.org/styles/liberty';
const IMAGERY: StyleSpecification = {
  version: 8,
  sources: { imagery: { type: 'raster', tileSize: 256, maxzoom: 16, attribution: 'Imagery: USGS The National Map',
    tiles: ['https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}'] } },
  layers: [{ id: 'imagery', type: 'raster', source: 'imagery' }],
};
const EMPTY = { type: 'FeatureCollection' as const, features: [] };

function boundaryShape(points: [number, number][]) {
  if (!points.length) return EMPTY;
  const geometry = points.length < 3
    ? { type: 'LineString' as const, coordinates: points.length === 1 ? [points[0], points[0]] : points }
    : { type: 'Polygon' as const, coordinates: [[...points, points[0]]] };
  return { type: 'FeatureCollection' as const, features: [{ type: 'Feature' as const, properties: {}, geometry }] };
}

interface Props { point: Point | null; wells: Station[]; onSelect: (p: Point) => void }

export function MapView({ point, wells, onSelect }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [satellite, setSatellite] = useState(false);
  const [styleVersion, setStyleVersion] = useState(0);
  const [panel, setPanel] = useState(false);
  const [layerState, setLayerState] = useState<LayerState>({});
  const [drawing, setDrawing] = useState(false);
  const [boundary, setBoundary] = useState<[number, number][]>([]);
  const [message, setMessage] = useState('');
  const stations = useApi<{ stations: Station[] }>('stations');
  const layers = useApi<{ layers: MapLayer[] }>('layers');

  // The map is created once, so handlers read current values through this ref.
  const live = useRef({ drawing, onSelect });
  live.current = { drawing, onSelect };

  useEffect(() => {
    const m = new maplibregl.Map({ container: host.current!, style: STREET, center: point ? [point.lon, point.lat] : [25.5, 64.5], zoom: point ? 10 : 6 });
    map.current = m;
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-right');
    m.addControl(new maplibregl.ScaleControl(), 'bottom-left');
    m.on('click', (e) => {
      if (live.current.drawing) setBoundary((b) => [...b, [e.lngLat.lng, e.lngLat.lat]]);
      else live.current.onSelect({ lat: e.lngLat.lat, lon: e.lngLat.lng });
    });
    m.getCanvas().addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { const c = m.getCenter(); live.current.onSelect({ lat: c.lat, lon: c.lng }); }
    });
    m.on('style.load', () => setStyleVersion((v) => v + 1));
    m.on('error', (e) => {
      console.debug('[map]', e.error);
      setMessage('Some map tiles could not be loaded. You can still search for a place.');
    });
    return () => { m.remove(); map.current = null; };
  }, []);

  const firstStyle = useRef(true);
  useEffect(() => {
    if (firstStyle.current) { firstStyle.current = false; return; }
    map.current?.setStyle(satellite ? IMAGERY : STREET, { diff: false });
  }, [satellite]);

  useEffect(() => {
    if (!point || !map.current) return;
    const marker = new maplibregl.Marker({ color: '#c2620d' }).setLngLat([point.lon, point.lat]).addTo(map.current);
    map.current.easeTo({ center: [point.lon, point.lat], zoom: Math.max(map.current.getZoom(), 9) });
    return () => { marker.remove(); };
  }, [point?.lat, point?.lon]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const dots = [...(stations.data?.stations ?? []).map((s) => ({ s, color: '#0a5a8a', what: 'Station' })), ...wells.map((s) => ({ s, color: '#0f8f8c', what: 'Well' }))];
    const markers = dots.map(({ s, color, what }) => {
      const el = document.createElement('button');
      el.type = 'button';
      el.setAttribute('aria-label', `${what}: ${s.name}`);
      el.style.cssText = `width:16px;height:16px;border-radius:50%;border:2px solid #fff;background:${color};padding:0;cursor:pointer`;
      el.addEventListener('click', (e) => e.stopPropagation());
      return new maplibregl.Marker({ element: el }).setLngLat([s.lon, s.lat]).setPopup(new maplibregl.Popup({ offset: 12 }).setText(`${what}: ${s.name}`)).addTo(m);
    });
    return () => markers.forEach((x) => x.remove());
  }, [stations.data, wells]);

  // Custom layers are added again whenever the base style changes.
  useEffect(() => {
    const m = map.current;
    if (!m || !styleVersion) return;
    for (const l of layers.data?.layers ?? []) {
      const on = l.id in layerState;
      if (on && !m.getSource(l.id)) m.addSource(l.id, { type: 'raster', tiles: [l.url], tileSize: l.tileSize, minzoom: l.minZoom, attribution: l.attribution });
      if (on && !m.getLayer(l.id)) m.addLayer({ id: l.id, type: 'raster', source: l.id, minzoom: l.minZoom });
      if (m.getLayer(l.id)) {
        m.setLayoutProperty(l.id, 'visibility', on ? 'visible' : 'none');
        if (on) m.setPaintProperty(l.id, 'raster-opacity', layerState[l.id]);
      }
    }
    if (!m.getSource('boundary')) {
      m.addSource('boundary', { type: 'geojson', data: EMPTY });
      m.addLayer({ id: 'boundary-fill', type: 'fill', source: 'boundary', paint: { 'fill-color': '#c2620d', 'fill-opacity': 0.2 } });
      m.addLayer({ id: 'boundary-line', type: 'line', source: 'boundary', paint: { 'line-color': '#c2620d', 'line-width': 3 } });
    }
    (m.getSource('boundary') as GeoJSONSource).setData(boundaryShape(boundary));
  }, [styleVersion, layers.data, layerState, boundary]);

  const locate = () => {
    if (!navigator.geolocation) { setMessage('This browser cannot share its location.'); return; }
    navigator.geolocation.getCurrentPosition(
      (p) => onSelect({ lat: p.coords.latitude, lon: p.coords.longitude }),
      (e) => setMessage(e.code === 1 ? 'Location permission was denied.' : 'Your location could not be found.'),
    );
  };
  const tool = (label: string, icon: React.ReactNode, onClick: () => void, pressed?: boolean) =>
    <button type="button" className={`btn icon${pressed ? ' primary' : ''}`} aria-label={label} title={label} aria-pressed={pressed} onClick={onClick}>{icon}</button>;

  return (
    <>
      <div ref={host} className="map" role="region" aria-label="Map. Click to choose a point, or press Enter to choose the centre." />
      <div className="map-tools">
        {tool('Map layers', <Layers size={18} />, () => setPanel(!panel), panel)}
        {tool('Satellite imagery', <Satellite size={18} />, () => setSatellite(!satellite), satellite)}
        {tool(drawing ? 'Finish boundary' : 'Draw field boundary', <Pentagon size={18} />, () => {
          if (drawing && boundary.length < 3) { setBoundary([]); setMessage('A boundary needs at least 3 points.'); }
          else setMessage(drawing ? '' : 'Click each corner of the field, then press the boundary button again.');
          setDrawing(!drawing);
        }, drawing)}
        {boundary.length > 0 && tool('Clear boundary', <Trash2 size={18} />, () => { setBoundary([]); setMessage(''); })}
        {tool('Use my location', <LocateFixed size={18} />, locate)}
        {tool('Choose the map centre', <Crosshair size={18} />, () => { const c = map.current?.getCenter(); if (c) onSelect({ lat: c.lat, lon: c.lng }); })}
      </div>
      {panel && <LayerPanel layers={layers.data?.layers ?? []} state={layerState} onChange={setLayerState} onClose={() => setPanel(false)} />}
      {message && <p className="alert map-msg" role="status">{message}</p>}
    </>
  );
}
