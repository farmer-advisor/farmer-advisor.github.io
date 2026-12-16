import type { ReactNode } from 'react';
import type { Section } from '../../domain/types';
import type { Loaded } from '../../lib/api';

/** One place for loading, failure, no data and outside-region states. */
export function DataSection<T>({ name, load, children }: { name: string; load: Loaded<Section<T>>; children: (data: T) => ReactNode }) {
  if (load.loading) return <div className="skeleton" role="status"><span className="sr-only">Loading {name}</span></div>;
  const failed = load.error ?? (load.data?.status === 'error' ? load.data.warnings[0]?.message ?? 'The provider did not respond.' : undefined);
  if (failed) {
    return <div className="alert error stack" role="alert"><p>Could not load {name}. {failed}</p>
      <div><button className="btn" type="button" onClick={load.retry}>Try again</button></div></div>;
  }
  if (load.data?.status === 'out_of_coverage') return <p className="alert">This point is outside the covered region. Choose another point.</p>;
  if (!load.data?.data) return <p className="alert">No {name} data for this point.</p>;
  return <>{children(load.data.data)}</>;
}
