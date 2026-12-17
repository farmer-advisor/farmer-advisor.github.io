import type { ForecastData } from '../../domain/types';
import { shortDate, useSettings } from '../../lib/settings';

export function ForecastStrip({ data }: { data: ForecastData }) {
  const { fmt } = useSettings();
  return (
    <section className="stack"><h3>Forecast and alerts</h3>
      {data.alerts.map((a, i) => <p key={i} className="alert">{a.headline ?? 'Active weather alert'}</p>)}
      {data.frost.length ? data.frost.map((f) => <p key={f.date} className={`alert${f.level === 'damaging' ? ' error' : ''}`}>Frost {f.level} on {shortDate(f.date)}: low {fmt.temp(f.tMinC)}</p>) : <p>No frost risk in the forecast.</p>}
      <div className="forecast-strip" tabIndex={0} role="group" aria-label="Seven-day forecast">
        {data.days.map((d) => (
          <div className="card small num" key={d.date}><strong>{shortDate(d.date)}</strong>
            <div>High {fmt.temp(d.tMaxC)}</div><div>Low {fmt.temp(d.tMinC)}</div><div>Chance {d.popPct ?? 'n/a'}%</div><div>Rain {fmt.depth(d.qpfMm)}</div><div>ET {fmt.depth(d.fretMm)}</div></div>
        ))}
      </div>
      <p className="small muted">Issued {new Date(data.issuedAt).toLocaleString('en')}. ET is the forecast reference crop water demand.</p>
    </section>
  );
}
