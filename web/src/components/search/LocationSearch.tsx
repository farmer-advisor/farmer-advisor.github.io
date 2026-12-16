import { Search } from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import type { Place } from '../../domain/types';
import { useApi } from '../../lib/api';

export function LocationSearch({ onSelect }: { onSelect: (p: Place) => void }) {
  const id = useId();
  const [text, setText] = useState('');
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  useEffect(() => { const t = setTimeout(() => setQuery(text.trim()), 250); return () => clearTimeout(t); }, [text]);
  const found = useApi<{ results: Place[] }>(query.length >= 2 ? `geocode?q=${encodeURIComponent(query)}` : null);
  const results = found.data?.results ?? [];
  const choose = (p: Place) => { setText(p.label); setOpen(false); onSelect(p); };
  const visible = open && text.trim().length >= 2;

  return (
    <div className="search" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <div><Search size={20} aria-hidden />
        <input type="search" role="combobox" aria-label="Search for a place" placeholder="Search for a place" maxLength={200} value={text}
          aria-expanded={visible} aria-controls={id} aria-activedescendant={visible && results[active] ? `${id}-${active}` : undefined}
          onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true); setActive(0); }}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setOpen(false);
            if (e.key === 'Enter' && visible && results[active]) { e.preventDefault(); choose(results[active]); }
            if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && results.length) {
              e.preventDefault();
              setActive((active + (e.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length);
            }
          }} /></div>
      {visible && (
        <ul id={id} role="listbox" aria-label="Places">
          {results.map((p, i) => (
            <li key={`${p.label}${p.lat}`} id={`${id}-${i}`} role="option" aria-selected={i === active}
              onMouseDown={(e) => e.preventDefault()} onClick={() => choose(p)}>{p.label}</li>
          ))}
          {!results.length && <li className="muted">{found.error ?? (found.data ? 'No matching places.' : 'Searching…')}</li>}
        </ul>
      )}
    </div>
  );
}
