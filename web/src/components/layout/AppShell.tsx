import { Menu, Monitor, Moon, Sun } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useSettings, type Theme } from '../../lib/settings';
import { ChatPanel } from '../chat/ChatPanel';

const LINKS = [['/explore', 'Explorer'], ['/advisor', 'Irrigation'], ['/fields', 'Fields'], ['/methods', 'Methods']];
const NEXT: Record<Theme, Theme> = { light: 'dark', dark: 'system', system: 'light' };
const ICON = { light: Sun, dark: Moon, system: Monitor };

export function AppShell() {
  const { theme, setTheme } = useSettings();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  const Icon = ICON[theme];
  return (
    <>
      <a className="sr-only" href="#main">Skip to main content</a>
      <header className="header">
        <Link className="brand" to="/">Field Advisor Finland</Link>
        <nav className={open ? 'open' : ''} aria-label="Main">{LINKS.map(([to, label]) => <NavLink key={to} to={to}>{label}</NavLink>)}</nav>
        <button type="button" className="btn icon menu-btn" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}><Menu size={18} /></button>

        <button type="button" className="btn icon" aria-label={`Theme: ${theme}. Switch to ${NEXT[theme]}.`} onClick={() => setTheme(NEXT[theme])}><Icon size={18} /></button>
      </header>
      <div className="sample-bar">Synthetic sample data unless the server runs with live Finnish data. Not for real irrigation decisions yet.</div>
      <main id="main"><Outlet /></main>
      {pathname !== '/explore' && <footer className="footer small muted">Decision support only. Check the field before you irrigate.</footer>}
      <ChatPanel />
    </>
  );
}
