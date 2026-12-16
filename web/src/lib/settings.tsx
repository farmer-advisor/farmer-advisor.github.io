import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';

export type Units = 'us' | 'metric';
export type Theme = 'light' | 'dark' | 'system';

/** Browser storage that keeps working when storage is blocked. */
export function useStored<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try { const raw = localStorage.getItem(key); return raw ? (JSON.parse(raw) as T) : initial; } catch { return initial; }
  });
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage is blocked */ } }, [key, value]);
  return [value, setValue] as const;
}

function makeFormat(units: Units) {
  const us = units === 'us';
  const n = (v: number | null | undefined, digits: number, unit: string) => (v == null ? 'n/a' : `${v.toFixed(digits)} ${unit}`);
  return {
    depthUnit: us ? 'in' : 'mm', tempUnit: us ? '°F' : '°C', lengthUnit: us ? 'ft' : 'm',
    depthValue: (mm: number) => (us ? mm / 25.4 : mm), tempValue: (c: number) => (us ? c * 1.8 + 32 : c), lengthValue: (m: number) => (us ? m / 0.3048 : m),
    depth: (mm?: number | null) => n(mm == null ? mm : us ? mm / 25.4 : mm, us ? 2 : 1, us ? 'in' : 'mm'),
    temp: (c: number) => `${(us ? c * 1.8 + 32 : c).toFixed(0)}°`,
    length: (m: number) => n(us ? m / 0.3048 : m, us ? 1 : 2, us ? 'ft' : 'm'),
    distance: (km?: number) => n(km == null ? km : us ? km / 1.609344 : km, 1, us ? 'mi' : 'km'),
  };
}
export type Format = ReturnType<typeof makeFormat>;

interface Settings { units: Units; setUnits: (u: Units) => void; theme: Theme; setTheme: (t: Theme) => void; dark: boolean; fmt: Format }
const Context = createContext<Settings | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [units, setUnits] = useStored<Units>('units', 'metric');
  const [theme, setTheme] = useStored<Theme>('theme', 'system');
  const [systemDark, setSystemDark] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches);
  useEffect(() => {
    const query = matchMedia('(prefers-color-scheme: dark)');
    const listen = () => setSystemDark(query.matches);
    query.addEventListener('change', listen);
    return () => query.removeEventListener('change', listen);
  }, []);
  const dark = theme === 'dark' || (theme === 'system' && systemDark);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  return <Context.Provider value={{ units, setUnits, theme, setTheme, dark, fmt: makeFormat(units) }}>{children}</Context.Provider>;
}

export function useSettings() {
  const value = useContext(Context);
  if (!value) throw new Error('useSettings needs SettingsProvider');
  return value;
}

/** Local calendar date, not UTC. */
export const isoDate = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const shortDate = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString('en', { weekday: 'short', month: 'short', day: 'numeric' });
