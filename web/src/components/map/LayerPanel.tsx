import { X } from 'lucide-react';
import type { MapLayer } from '../../domain/types';

export type LayerState = Record<string, number>; // layer id -> opacity; absent means hidden

export function LayerPanel({ layers, state, onChange, onClose }: { layers: MapLayer[]; state: LayerState; onChange: (s: LayerState) => void; onClose: () => void }) {
  const groups = [...new Set(layers.map((l) => l.group))];
  return (
    <section className="card stack layers" aria-label="Map layers">
      <div className="row between"><h2>Map layers</h2><button type="button" className="btn icon" aria-label="Close map layers" onClick={onClose}><X size={18} /></button></div>
      {groups.map((g) => (
        <fieldset key={g} className="stack" style={{ border: 0, padding: 0, margin: 0 }}><legend><strong>{g}</strong></legend>
          {layers.filter((l) => l.group === g).map((l) => {
            const on = l.id in state;
            return (
              <div key={l.id}>
                <label className="row"><input type="checkbox" checked={on} onChange={() => {
                  const next = { ...state };
                  if (on) delete next[l.id]; else next[l.id] = l.defaultOpacity;
                  onChange(next);
                }} />{l.name}</label>
                {on && <label className="row small">Opacity<input type="range" min={0} max={1} step={0.05} value={state[l.id]}
                  onChange={(e) => onChange({ ...state, [l.id]: Number(e.target.value) })} /></label>}
                <p className="small muted">{l.caveat} {l.minZoom > 0 && `Visible from zoom ${l.minZoom}.`} Source: {l.attribution}.</p>
              </div>
            );
          })}
        </fieldset>
      ))}
    </section>
  );
}
