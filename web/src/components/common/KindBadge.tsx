import type { Kind } from '../../domain/types';

const LABEL: Record<Kind, [string, string]> = {
  observed: ['Observed', 'Measured by an instrument'],
  estimated: ['Estimated', 'Inferred from radar or a grid'],
  derived: ['Derived', 'Calculated from observations'],
  forecast: ['Forecast', 'A prediction that can change'],
  modeled: ['Modeled', 'Simulated by the water balance'],
  mapped: ['Mapped estimate', 'A map value for an area, not your field'],
  interpretation: ['Interpretation', 'A plain-language reading of the data'],
};

export const KindBadge = ({ kind }: { kind: Kind }) =>
  <span className={`badge ${kind}`} title={LABEL[kind][1]}>{LABEL[kind][0]}</span>;
