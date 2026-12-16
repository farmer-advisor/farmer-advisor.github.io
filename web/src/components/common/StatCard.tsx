import type { Kind } from '../../domain/types';
import { KindBadge } from './KindBadge';

interface Props { label: string; value: string; note?: string; kind?: Kind; onOpen?: () => void }

export function StatCard({ label, value, note, kind, onOpen }: Props) {
  const body = <><span className="muted small">{label}</span><strong className="num">{value}</strong>
    {note && <span className="small muted">{note}</span>}{kind && <KindBadge kind={kind} />}</>;
  return onOpen
    ? <button type="button" className="card stat" onClick={onOpen}>{body}</button>
    : <div className="card stat">{body}</div>;
}
