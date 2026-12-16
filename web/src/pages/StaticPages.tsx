import { Link, useNavigate } from 'react-router-dom';
import { LocationSearch } from '../components/search/LocationSearch';

export function Home() {
  const go = useNavigate();
  const layers = [['Weather', '#2f74c0', 'Rain, forecast and water demand'], ['Crop', '#0f8f8c', 'Water use by growth stage'],
    ['Root zone', '#8a6242', 'Water the soil can hold'], ['Groundwater', '#0a5a8a', 'Level and trend nearby']];
  return (
    <div className="page stack" style={{ gap: 48 }}>
      <section className="hero">
        <div className="stack">
          <h1>Decide today's irrigation with the numbers in view</h1>
          <p className="muted">Check soil, weather and groundwater at any point, then get a daily decision you can trace.</p>
          <LocationSearch onSelect={(p) => go(`/explore?lat=${p.lat.toFixed(5)}&lon=${p.lon.toFixed(5)}`)} />
          <div className="row"><Link className="btn primary" to="/explore?lat=28.10000&lon=-81.70000">Open a sample field</Link><Link className="btn" to="/advisor">Set up a field</Link></div>
        </div>
        <svg viewBox="0 0 420 320" role="img" aria-label="Four parts of a field: weather, crop, root zone and groundwater">
          {layers.map(([name, color, text], i) => (
            <g key={name} transform={`translate(0 ${i * 80})`}>
              <rect width="420" height="76" rx="6" fill={color} /><text x="20" y="34" fill="#fff" fontSize="19" fontWeight="700">{name}</text>
              <text x="20" y="57" fill="#fff" fontSize="14">{text}</text>
            </g>
          ))}
        </svg>
      </section>
      <section className="two">
        <Link className="card stack" to="/explore"><h2>Explorer</h2><p>See the soil, weather, wells and climate at one point.</p></Link>
        <Link className="card stack" to="/advisor"><h2>Irrigation Advisor</h2><p>Get an amount, a run time and a 7-day plan for your field.</p></Link>
      </section>
      <section className="stack"><h2>Limits</h2><p>No yield forecasts and no chemical rates. Results support your judgment and do not replace it.</p></section>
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
  <div className="page stack"><h1>Methods</h1><div className="table-wrap"><table>
    <thead><tr><th>Part</th><th>How it works</th><th>Source</th></tr></thead>
    <tbody>{METHODS.map((m) => <tr key={m[0]}><td><strong>{m[0]}</strong></td><td>{m[1]}</td><td>{m[2]}</td></tr>)}</tbody></table></div></div>
);

export const NotFound = () => <div className="page stack"><h1>Page not found</h1><div><Link className="btn primary" to="/">Go to the home page</Link></div></div>;
