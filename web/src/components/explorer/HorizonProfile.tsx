import type { Horizon } from '../../domain/types';

function fill(h: Horizon) {
  if (h.sandPct == null) return '#8d8d90';
  if (h.sandPct > 85) return '#d8b883';
  return (h.clayPct ?? 0) > 30 ? '#a0583c' : '#b98a5d';
}

export function HorizonProfile({ horizons, rootDepthCm }: { horizons: Horizon[]; rootDepthCm: number }) {
  const bottom = Math.max(...horizons.map((h) => h.bottomCm), rootDepthCm);
  const y = (cm: number) => 14 + (cm / bottom) * 250;
  return (
    <svg viewBox="0 0 360 282" role="img" aria-label={`Soil layers to ${bottom} cm; root zone to ${rootDepthCm} cm`} style={{ maxWidth: 460 }}>
      {horizons.map((h) => (
        <g key={`${h.name}${h.topCm}`}>
          <rect x="52" y={y(h.topCm)} width="180" height={y(h.bottomCm) - y(h.topCm)} fill={fill(h)} stroke="#fff" />
          <text x="62" y={(y(h.topCm) + y(h.bottomCm)) / 2 + 4} fontSize="12" fill="#1d1710">{h.name} · {h.texture}</text>
          <text x="44" y={y(h.topCm) + 4} textAnchor="end" fontSize="12" fill="var(--text-2)">{h.topCm}</text>
        </g>
      ))}
      <text x="44" y={y(bottom) + 4} textAnchor="end" fontSize="12" fill="var(--text-2)">{bottom} cm</text>
      <line x1="52" x2="248" y1={y(rootDepthCm)} y2={y(rootDepthCm)} stroke="var(--irrigation)" strokeWidth="3" strokeDasharray="7 4" />
      <text x="254" y={y(rootDepthCm) + 4} fontSize="12" fill="var(--text)">Root zone {rootDepthCm} cm</text>
    </svg>
  );
}
