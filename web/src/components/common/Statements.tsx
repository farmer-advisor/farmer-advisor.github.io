import type { Statement } from '../../domain/types';
import { KindBadge } from './KindBadge';

export const Statements = ({ items }: { items: Statement[] }) => (
  <section>
    <h3>What this means</h3>
    {items.map((s) => (
      <div className="statement" key={s.id}>
        <p>{s.text}</p>
        <div className="row small muted"><KindBadge kind={s.kind} /><span>Based on: {s.basis}</span></div>
      </div>
    ))}
  </section>
);
