import type { ForecastData } from '../../domain/types';
import { shortDate, useSettings } from '../../lib/settings';

export function ForecastStrip({ data }: { data: ForecastData }) {
  const { fmt } = useSettings();
  return (
    <section className="stack"><h3>Forecast and alerts</h3>
      {data.alerts.length ? data.alerts.map((a, i) => <p key={i} className="alert">{a.headline ?? 'Active weather alert'}</p>) : <p>No active weather alerts.</p>}
      <div className="forecast-strip" tabIndex={0} role="group" aria-label="Seven-day forecast">
        {data.days.map((d) => (
          <div className="card small num" key={d.date}><strong>{shortDate(d.date)}</strong>
            <div>High {fmt.temp(d.tMaxC)}</div><div>Low {fmt.temp(d.tMinC)}</div><div>Chance {d.popPct}%</div><div>Rain {fmt.depth(d.qpfMm)}</div><div>ET {fmt.depth(d.fretMm)}</div></div>
        ))}
      </div>
      <p className="small muted">Issued {new Date(data.issuedAt).toLocaleString('en')}. ET is the forecast reference crop water demand.</p>
    </section>
  );
}
