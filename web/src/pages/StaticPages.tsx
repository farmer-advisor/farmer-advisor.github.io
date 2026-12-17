import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Landscape } from '../components/home/Landscape';
import { LocationSearch } from '../components/search/LocationSearch';
import type { Advice } from '../domain/types';
import { SAMPLE_BASE, STATIC_MODE } from '../lib/config';
import { shortDate, useSettings } from '../lib/settings';
import { manifest, type Site } from '../lib/staticApi';

const SAMPLE_POINT = '/explore?lat=60.81000&lon=23.49000';
const explore = (lat: number, lon: number) => `/explore?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}`;

/** Original illustration (fixed daylight colours in both themes): a cut through a field, from the sky down to the groundwater. Each band is one
 * of the things the app reads at a point, and is labelled with the tab that shows it. */
function CrossSection() {
  const stems = Array.from({ length: 16 }, (_, i) => 26 + i * 22);
  const labels: [string, string, number, number][] = [
    ['Weather', 'Rain, forecast, frost', 58, 70], ['Crop', 'Water use by stage', 128, 130],
    ['Root zone', 'Water the soil holds', 232, 232], ['Groundwater', 'Level at nearby tubes', 432, 432],
  ];
  return (
    <svg className="cross-section" viewBox="0 0 664 480" role="img" aria-labelledby="cs-title">
      <defs><clipPath id="cs-scene"><rect width="470" height="480" rx="14" /></clipPath></defs>
      <title id="cs-title">A cut through a field: weather above, the crop, the root zone in the soil, and groundwater below, with a monitoring tube reaching it.</title>
      <g clipPath="url(#cs-scene)">
      <rect width="470" height="170" fill="#e2ebf0" />
      <circle cx="78" cy="62" r="24" fill="#d9b45a" />
      <g fill="#ffffff"><circle cx="300" cy="40" r="18" /><circle cx="328" cy="30" r="24" /><circle cx="358" cy="42" r="16" /><rect x="284" y="40" width="90" height="18" rx="9" /></g>
      <g stroke="#2a67a3" strokeWidth="2.5" strokeLinecap="round">{[296, 312, 328, 344, 360].map((x, i) => <line key={x} x1={x} y1={64 + (i % 2) * 6} x2={x - 4} y2={78 + (i % 2) * 6} />)}</g>
      <rect y="170" width="470" height="120" fill="#87603e" />
      <g stroke="#ffffff" strokeOpacity=".45" strokeWidth="1.5" fill="none" strokeLinecap="round">
        {stems.map((x, i) => <path key={x} d={`M${x} 170 q${i % 2 ? 6 : -6} 30 ${i % 2 ? 2 : -3} ${48 + (i % 3) * 14} M${x} 186 q${i % 2 ? -10 : 10} 14 ${i % 2 ? -16 : 15} 30`} />)}
      </g>
      <line x1="0" x2="470" y1="248" y2="248" stroke="#ffffff" strokeWidth="1.5" strokeDasharray="5 5" strokeOpacity=".7" />
      <rect y="290" width="470" height="92" fill="#5c4632" />
      <rect y="382" width="470" height="98" fill="#8eabc9" />
      <path d="M0 382 q30 -6 60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t50 0" fill="none" stroke="#2a67a3" strokeWidth="2.5" />
      <g stroke="#5b8a3a" strokeWidth="2.5" strokeLinecap="round">{stems.map((x, i) => <line key={x} x1={x} y1="170" x2={x + (i % 2 ? 3 : -2)} y2={112 + (i % 3) * 6} />)}</g>
      <g fill="#d9b45a">{stems.map((x, i) => <ellipse key={x} cx={x + (i % 2 ? 4 : -3)} cy={104 + (i % 3) * 6} rx="4" ry="11" transform={`rotate(${i % 2 ? 10 : -8} ${x} ${104 + (i % 3) * 6})`} />)}</g>
      <rect x="404" y="140" width="16" height="320" rx="3" fill="#ffffff" stroke="#46524b" strokeWidth="1.5" />
      <rect x="407" y="396" width="10" height="61" rx="2" fill="#2a67a3" />
      </g>
      <g fontFamily="var(--font-body)">
        {labels.map(([name, note, y, from]) => (
          <g key={name}>
            <path d={`M${name === 'Groundwater' ? 424 : 440} ${from} H488`} stroke="var(--text-3)" strokeWidth="1" />
            <circle cx={name === 'Groundwater' ? 424 : 440} cy={from} r="3" fill="var(--text-2)" />
            <text x="498" y={y} fontSize="20" fontWeight="650" fill="var(--text)">{name}</text>
            <text x="498" y={y + 22} fontSize="15" fill="var(--text-2)">{note}</text>
          </g>
        ))}
      </g>
    </svg>
  );
}

/** The real sample answer for the demo field, so the home page shows what the advisor returns. */
function SampleDecision() {
  const { fmt } = useSettings();
  const [advice, setAdvice] = useState<Advice | null>(null);
  useEffect(() => {
    fetch(`${SAMPLE_BASE}/advisor/recommend.json`).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`recommend.json answered ${r.status}`))))
      .then((a: Advice) => setAdvice(a), (e) => console.debug('[home] no sample decision', e));
  }, []);
  if (!advice?.decision) return null;
  const d = advice.decision, stress = advice.uncertainty.stressByDay;
  const top = Math.max(0.01, ...stress.map((x) => x.share));
  const title = d.action === 'irrigate' ? `Irrigate ${fmt.depth(d.grossMm)} today` : d.action === 'skip' ? 'Skip irrigation today' : 'Watch the field today';
  const runTime = d.durationHours == null ? null : `${Math.floor(d.durationHours)} h ${Math.round((d.durationHours % 1) * 60)} min`;
  return (
    <figure className="mock-decision" style={{ margin: 0 }}>
      <div className="top"><span className="small muted">Sample answer for the demo field in Jokioinen</span><strong>{title}</strong>
        {runTime && d.action === 'irrigate' && <span>Run the system for about {runTime}.</span>}</div>
      <div className="days">
        {advice.plan.map((p, i) => (
          <div key={p.date}><span className="num">{shortDate(p.date).split(',')[0]}</span>
            <i aria-hidden style={{ height: `${6 + 54 * ((stress[i]?.share ?? 0) / top)}px`, background: p.grossMm ? 'var(--irrigation)' : 'var(--et)' }} />
            <span className="num muted">{Math.round(100 * (stress[i]?.share ?? 0))}%</span></div>
        ))}
      </div>
      <figcaption className="foot">Bar height and figure: share of {advice.uncertainty.members} simulated futures with crop stress that day. Teal marks the irrigation day. Synthetic sample data.</figcaption>
    </figure>
  );
}

function SamplePlaces() {
  const [sites, setSites] = useState<Site[]>([]);
  useEffect(() => { if (STATIC_MODE) manifest().then((m) => setSites(m.sites), (e) => console.debug('[home] no sample manifest', e)); }, []);
  if (!sites.length) return null;
  return (
    <section><div className="wrap">
      <h2>Open one of {sites.length} sample places</h2>
      <p className="section-lead">The online preview carries a sample answer for each place below, from Mariehamn to Sodankylä. Any other point on the map uses the nearest one.</p>
      <ul className="places section-body">{sites.map((s) => <li key={s.slug}><Link to={explore(s.lat, s.lon)}>{s.name}<span>{s.region}</span></Link></li>)}</ul>
    </div></section>
  );
}

const LAYERS = [
  ['Weather', 'var(--rain)', 'Rain, temperature and reference water demand at the nearest station, a seven-day forecast and frost nights.', 'Planned source: FMI open data'],
  ['Crop', 'var(--field)', 'Water use for Finnish crops by growth stage, with the effective temperature sum since 1 January.', 'Method: FAO-56 crop coefficients'],
  ['Root zone', 'var(--soil)', 'How much water the soil can hold, from the texture class on your soil test (viljavuustutkimus).', 'Finnish soil texture classes'],
  ['Groundwater', 'var(--irrigation)', 'Depth to water and its 30-day change at monitoring tubes near the point.', 'Planned source: SYKE monitoring'],
];

export function Home() {
  const go = useNavigate();
  return (
    <div className="home">
      <section className="opening">
        <Landscape />
        <div className="wrap opening-text">
          <h1>Know if your field needs water today</h1>
          <p className="lead">Pick a field anywhere in Finland. See its soil, weather and groundwater, then get today's irrigation amount and a seven-day plan.</p>
          <LocationSearch onSelect={(p) => go(explore(p.lat, p.lon))} />
          <div className="row actions"><Link className="btn primary big" to={SAMPLE_POINT}>Open a sample field</Link><Link className="btn ghost big" to="/advisor">Set up your field</Link></div>
        </div>
      </section>

      <section className="readings"><div className="wrap">
        <div className="readings-grid">
          <div>
            <h2>Four readings at any point</h2>
            <p className="section-lead">Click the map or search for a place. The Explorer also shows groundwater areas, Natura 2000 sites, flood risk and the current drought level there.</p>
            <ul className="layers-list section-body">
              {LAYERS.map(([name, color, text, src]) => <li key={name}><span className="swatch" style={{ background: color }} /><div><h3>{name}</h3><p>{text}</p><span className="src">{src}</span></div></li>)}
            </ul>
          </div>
          <figure><CrossSection /><figcaption>Illustration. Each band is a tab in the Explorer.</figcaption></figure>
        </div>
      </div></section>

      <section className="band"><div className="wrap decision-demo">
        <div>
          <h2>One answer for today, and the plan behind it</h2>
          <p className="section-lead">The Irrigation Advisor runs a daily water balance for your field and tries hundreds of possible weather futures.</p>
          <ol className="section-body">
            <li><span>1</span><div><h3>Describe the field</h3><p>Location, crop and sowing date, irrigation system and soil class.</p></div></li>
            <li><span>2</span><div><h3>Add what you know</h3><p>A day the soil was thoroughly wet, rain gauge readings, past irrigation.</p></div></li>
            <li><span>3</span><div><h3>Read the decision</h3><p>Amount, run time, the next planned day and a receipt you can check later.</p></div></li>
          </ol>
        </div>
        <SampleDecision />
      </div></section>

      <SamplePlaces />

      <section><div className="wrap">
        <h2>How the numbers are made</h2>
        <p className="section-lead">Published methods only, so every figure can be traced. The full table is on the <Link to="/methods">Methods page</Link>.</p>
        <dl className="method-list section-body">{METHODS.map(([part, how, src]) => <div key={part}><dt>{part}</dt><dd>{how}</dd><dd className="src">{src}</dd></div>)}</dl>
      </div></section>

      <section><div className="wrap limits">
        <h2>What it will not do</h2>
        <ul>
          <li>No yield forecasts and no fertiliser or chemical rates.</li>
          <li>Map values describe an area, not your exact field. Your soil test and your own readings come first.</li>
          <li>Uncertainty ranges are scenario based and not yet calibrated.</li>
          <li>Results support your judgment. Check the field before you irrigate.</li>
        </ul>
      </div></section>

      <section className="closing"><div className="wrap">
        <h2>Start with the field you know best</h2>
        <div className="row"><Link className="btn primary big" to={SAMPLE_POINT}>Open a sample field</Link><Link className="btn ghost big" to="/advisor">Set up your field</Link></div>
      </div></section>
    </div>
  );
}

export const Fields = () => (
  <div className="page stack"><h1>Saved fields</h1>
    <p>Accounts are not built in this starter. Your current setup is kept in this browser.</p>
    <p className="muted">The full requirements are in spec/features/19-accounts-fields.md.</p>
    <div><Link className="btn primary" to="/advisor">Open my setup</Link></div></div>
);

const METHODS = [
  ['Reference ET', 'FAO-56 Penman-Monteith from temperature, humidity, wind and solar radiation.', 'Allen et al. 1998'],
  ['Crop water use', 'Single crop coefficient with stage lengths scaled to the season.', 'Allen et al. 1998, chapters 6, 7 and 10'],
  ['Root-zone balance', 'Rain and irrigation add water; crop use, runoff and drainage remove it.', 'Allen et al. 1998, chapter 8'],
  ['Runoff', 'Curve number method.', 'USDA TR-55'],
  ['Irrigation plan', 'Dynamic programming across the forecast.', 'Bellman 1957'],
  ['Uncertainty', 'Many simulated futures. The spreads are assumptions and not yet calibrated.', 'Metropolis and Ulam 1949'],
];
export const Methods = () => (
  <div className="page stack"><h1>Methods</h1><p className="muted" style={{ maxWidth: '64ch' }}>Each part of the calculation follows a published method. The receipt for every recommendation lists the methods and data sources it used.</p><div className="card table-wrap" style={{ padding: 8 }}><table>
    <thead><tr><th>Part</th><th>How it works</th><th>Source</th></tr></thead>
    <tbody>{METHODS.map((m) => <tr key={m[0]}><td><strong>{m[0]}</strong></td><td>{m[1]}</td><td>{m[2]}</td></tr>)}</tbody></table></div></div>
);

export const NotFound = () => <div className="page stack"><h1>Page not found</h1><div><Link className="btn primary" to="/">Go to the home page</Link></div></div>;
