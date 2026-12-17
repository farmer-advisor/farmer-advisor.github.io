/**
 * Static stand-in for the API, used by the GitHub Pages build (see config.ts).
 *
 * It answers the same paths as the Python API from the JSON snapshot that scripts/build_static_api.py
 * writes. Domain mapping:
 *   a point on the map     -> outside the coverage polygon: the API's own "outside" answer;
 *                             inside: the nearest of the sample sites (the snapshot has one answer per site)
 *   weather start..end     -> the snapshot period with the closest number of days (7, 30 or 90)
 *   groundwater radiusKm   -> the closest snapshot radius (10, 25 or 50 km)
 *   advisor requests       -> only the demo field can be calculated; any other field gets a clear message
 */
import { SAMPLE_BASE } from './config';

const DEBUG = import.meta.env.DEV || new URLSearchParams(location.search).has('debug');

export interface Site { slug: string; name: string; region: string; lat: number; lon: number }
export interface Manifest { asOf: string; sites: Site[]; weatherDays: number[]; radiiKm: number[]; receiptId: string }
interface Place { label: string; name: string; region: string; kind: string; lat: number; lon: number; source: string }
interface Region { bbox: [number, number, number, number]; polygon: [number, number][] }

/** Thrown with an HTTP-like status so lib/api.ts can show it like a server error. */
export class StaticApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

const cache = new Map<string, Promise<unknown>>();

async function file<T>(rel: string, signal?: AbortSignal | null): Promise<T> {
  let pending = cache.get(rel) as Promise<T> | undefined;
  if (!pending) {
    pending = fetch(`${SAMPLE_BASE}/${rel}`).then(async (r) => {
      if (!r.ok) throw new StaticApiError(`The sample data file ${rel} is missing (${r.status}).`, r.status);
      return (await r.json()) as T;
    });
    pending.catch(() => cache.delete(rel));  // retry a failed file next time
    cache.set(rel, pending);
  }
  const value = await pending;
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  return value;
}

export const manifest = () => file<Manifest>('manifest.json');

/** Same ray casting as engine/data_sources/fi/region.py covered(). */
function covered(r: Region, lat: number, lon: number): boolean {
  const [s, n, w, e] = r.bbox;
  if (!(s <= lat && lat <= n && w <= lon && lon <= e)) return false;
  let inside = false;
  for (let i = 0, j = r.polygon.length - 1; i < r.polygon.length; j = i++) {
    const [xi, yi] = r.polygon[i], [xj, yj] = r.polygon[j];
    if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function km(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const rad = Math.PI / 180, dLat = (bLat - aLat) * rad, dLon = (bLon - aLon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(aLat * rad) * Math.cos(bLat * rad) * Math.sin(dLon / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

const closest = (options: number[], want: number) => options.reduce((a, b) => (Math.abs(b - want) < Math.abs(a - want) ? b : a));

/** Snapshot slug for a point, or 'outside' when it is outside the coverage area. */
export async function siteFor(lat: number, lon: number): Promise<{ slug: string; site?: Site; distanceKm?: number }> {
  const [m, r] = await Promise.all([manifest(), file<Region>('region.json')]);
  if (!covered(r, lat, lon)) return { slug: 'outside' };
  let best = m.sites[0], bestKm = Infinity;
  for (const s of m.sites) { const d = km(lat, lon, s.lat, s.lon); if (d < bestKm) { best = s; bestKm = d; } }
  return { slug: best.slug, site: best, distanceKm: bestKm };
}

/** Keys sorted, so the same object always gives the same text. */
function canonical(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(canonical).join(',')}]`;
  if (v && typeof v === 'object') {
    return `{${Object.keys(v).filter((k) => (v as Record<string, unknown>)[k] !== undefined).sort()
      .map((k) => `${JSON.stringify(k)}:${canonical((v as Record<string, unknown>)[k])}`).join(',')}}`;
  }
  return JSON.stringify(v);
}

const ONLY_DEMO = 'This online preview runs on built-in sample data and can only calculate the demo field. '
  + 'Choose "Load the demo field", or run the app with its API to calculate your own field.';

async function advisor(kind: 'recommend' | 'scenarios', body: Record<string, unknown>, signal?: AbortSignal | null) {
  const demo = await file<object>('advisor/demo-request.json', signal);
  const { scenarios: _ignored, ...request } = body;
  if (canonical(request) !== canonical(demo)) {
    if (DEBUG) console.debug('[static api] request is not the demo field', { request, demo });
    if (kind === 'scenarios') return { status: 'refused', message: ONLY_DEMO };
    throw new StaticApiError(ONLY_DEMO, 400);
  }
  return file(`advisor/${kind}.json`, signal);
}

/** Answer an API path (without the leading /api/) from the snapshot. */
export async function staticApi(path: string, init?: RequestInit): Promise<unknown> {
  const url = new URL(path, 'http://static.invalid/');
  const p = url.searchParams;
  const route = url.pathname.replace(/^\/+/, '');
  if (DEBUG) console.debug('[static api]', init?.method ?? 'GET', path);
  try {
    if (init?.method === 'POST') {
      let body: Record<string, unknown>;
      try { body = JSON.parse(String(init.body ?? '{}')); } catch { throw new StaticApiError('The request body is not JSON.', 400); }
      if (route === 'advisor/recommend') return await advisor('recommend', body, init.signal);
      if (route === 'advisor/scenarios') return await advisor('scenarios', body, init.signal);
      throw new StaticApiError(`The online preview has no answer for POST ${route}.`, 404);
    }
    if (['app-info', 'stations', 'layers'].includes(route)) return await file(`${route}.json`, init?.signal);
    if (route === 'geocode') {
      const q = (p.get('q') ?? '').trim().toLowerCase();
      const all = await file<Place[]>('places.json', init?.signal);
      const hits = all.filter((x) => x.name.toLowerCase().includes(q) || x.region.toLowerCase().includes(q))
        .sort((a, b) => Number(!a.name.toLowerCase().startsWith(q)) - Number(!b.name.toLowerCase().startsWith(q)) || a.name.localeCompare(b.name));
      return { results: hits.map(({ label, kind, lat, lon, source }) => ({ label, kind, lat, lon, source })) };
    }
    const receipt = route.match(/^receipts\/([^/]+)$/);
    if (receipt) return await file(`receipts/${encodeURIComponent(decodeURIComponent(receipt[1]))}.json`, init?.signal);
    const section = route.match(/^explorer\/(soil|weather|forecast|groundwater|context|climate)$/);
    if (section) {
      const lat = Number(p.get('lat')), lon = Number(p.get('lon'));
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) throw new StaticApiError('lat and lon are required.', 422);
      const { slug } = await siteFor(lat, lon);
      const m = await manifest();
      let name = slug;
      if (slug !== 'outside' && section[1] === 'weather') {
        const start = p.get('start'), end = p.get('end');
        const days = start && end ? Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1 : 30;
        name = `${slug}-${closest(m.weatherDays, days)}`;
      } else if (slug !== 'outside' && section[1] === 'groundwater') {
        name = `${slug}-${closest(m.radiiKm, Number(p.get('radiusKm') ?? 25))}`;
      }
      return await file(`explorer/${section[1]}/${name}.json`, init?.signal);
    }
    throw new StaticApiError(`The online preview has no sample data for ${route}.`, 404);
  } catch (e) {
    if (DEBUG && (e as Error).name !== 'AbortError') console.debug('[static api] failed', path, e);
    throw e;
  }
}
