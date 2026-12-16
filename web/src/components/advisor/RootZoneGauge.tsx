import type { Advice } from '../../domain/types';
import { useSettings } from '../../lib/settings';

export function RootZoneGauge({ zone }: { zone: Advice['rootZone'] }) {
  const { fmt } = useSettings();
  const left = zone.tawMm - zone.depletionMm;
  const stress = 100 * (1 - zone.rawMm / zone.tawMm);
  const y = (pct: number) => 10 + (200 * (100 - pct)) / 100;
  return (
    <div className="card stack"><h3>Water left in the root zone</h3>
      <svg viewBox="0 0 300 222" style={{ maxWidth: 320 }} role="img" aria-label={`${zone.percentAvailable.toFixed(0)}% left; stress begins below ${stress.toFixed(0)}%`}>
        <rect x="10" y="10" width="110" height="200" rx="6" fill="var(--surface-2)" stroke="var(--border-strong)" />
        <rect x="10" y={y(zone.percentAvailable)} width="110" height={210 - y(zone.percentAvailable)} rx="6" fill="var(--irrigation)" />
        <line x1="10" x2="136" y1={y(stress)} y2={y(stress)} stroke="var(--stress)" strokeWidth="3" strokeDasharray="6 4" />
        <text x="142" y={y(stress) + 5} fontSize="14" fill="var(--text)">Stress below {stress.toFixed(0)}%</text>
        <text x="142" y="32" fontSize="26" fontWeight="700" fill="var(--text)">{zone.percentAvailable.toFixed(0)}%</text>
      </svg>
      <p className="num">{fmt.depth(left)} of {fmt.depth(zone.tawMm)}</p></div>
  );
}
