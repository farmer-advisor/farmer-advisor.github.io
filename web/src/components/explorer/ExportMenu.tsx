import type { Point } from '../../domain/types';
import { saveCsv, saveJson } from '../../lib/export';
import type { Loads } from '../../pages/Explorer';

/** CSV files always use metric units, stated in each header. */
export function ExportMenu({ point, load }: { point: Point; load: Loads }) {
  const weather = load.weather.data?.data, forecast = load.forecast.data?.data;
  const run = (kind: string) => {
    if (kind === 'json') saveJson('field-report.json', { point, exportedAt: new Date().toISOString(), sections: Object.fromEntries(Object.entries(load).map(([k, l]) => [k, l.data ?? null])) });
    if (kind === 'weather' && weather) saveCsv('daily-weather.csv', ['date', ...weather.daily.map((s) => `${s.id} (${s.unit})`)], weather.daily[0].points.map((p, i) => [p.t, ...weather.daily.map((s) => s.points[i]?.v)]));
    if (kind === 'forecast' && forecast) saveCsv('forecast.csv', ['date', 'high (degC)', 'low (degC)', 'rain chance (%)', 'rain (mm)', 'reference ET (mm)'], forecast.days.map((d) => [d.date, d.tMaxC, d.tMinC, d.popPct, d.qpfMm, d.fretMm]));
    if (kind === 'print') window.print();
  };
  return (
    <select className="btn" aria-label="Export" value="" onChange={(e) => run(e.target.value)}>
      <option value="" disabled>Export</option><option value="json">Full report (JSON)</option>
      <option value="weather" disabled={!weather}>Daily weather (CSV)</option><option value="forecast" disabled={!forecast}>Forecast (CSV)</option><option value="print">Print report</option>
    </select>
  );
}
