import { Component, lazy, StrictMode, Suspense, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { SettingsProvider } from './lib/settings';
import { Fields, Home, Methods, NotFound } from './pages/StaticPages';
import '@fontsource-variable/schibsted-grotesk/wght.css';
import './styles/app.css';

const Explorer = lazy(() => import('./pages/Explorer'));
const Advisor = lazy(() => import('./pages/Advisor'));
const Receipt = lazy(() => import('./pages/Receipt'));

class ErrorBoundary extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {};
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) { console.error('[page error]', error); }
  render() {
    if (!this.state.error) return this.props.children;
    return <div className="page stack"><h1>This page stopped working</h1>
      {import.meta.env.DEV && <pre>{this.state.error.stack}</pre>}
      <div><button className="btn primary" onClick={() => location.reload()}>Reload the page</button></div></div>;
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><SettingsProvider><BrowserRouter><ErrorBoundary><Suspense fallback={<div className="page"><div className="skeleton" /></div>}>
    <Routes><Route element={<AppShell />}>
      <Route index element={<Home />} />
      <Route path="explore" element={<Explorer />} />
      <Route path="advisor" element={<Advisor />} />
      <Route path="fields" element={<Fields />} />
      <Route path="methods" element={<Methods />} />
      <Route path="receipts/:id" element={<Receipt />} />
      <Route path="*" element={<NotFound />} />
    </Route></Routes>
  </Suspense></ErrorBoundary></BrowserRouter></SettingsProvider></StrictMode>,
);
