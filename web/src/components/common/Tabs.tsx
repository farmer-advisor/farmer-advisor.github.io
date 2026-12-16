import type { ReactNode } from 'react';

interface Props<T extends string> { label: string; value: T; tabs: { id: T; label: string }[]; onChange: (id: T) => void; children: ReactNode }

export function Tabs<T extends string>({ label, value, tabs, onChange, children }: Props<T>) {
  return (
    <div className="stack">
      <div className="tabs" role="tablist" aria-label={label}
        onKeyDown={(e) => {
          const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (!step) return;
          const i = (tabs.findIndex((t) => t.id === value) + step + tabs.length) % tabs.length;
          onChange(tabs[i].id);
          e.currentTarget.querySelectorAll('button')[i].focus();
        }}>
        {tabs.map((t) => (
          <button key={t.id} id={`tab-${t.id}`} type="button" role="tab" aria-selected={t.id === value} aria-controls="tab-panel"
            tabIndex={t.id === value ? 0 : -1} onClick={() => onChange(t.id)}>{t.label}</button>
        ))}
      </div>
      <div id="tab-panel" role="tabpanel" aria-labelledby={`tab-${value}`}>{children}</div>
    </div>
  );
}
