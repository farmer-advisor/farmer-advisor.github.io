import { useEffect, useState } from 'react';
import { API_BASE, STATIC_MODE } from './config';
import { StaticApiError, staticApi } from './staticApi';

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}
const DEBUG = import.meta.env.DEV;

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  if (STATIC_MODE) {
    try {
      return (await staticApi(path, init)) as T;
    } catch (cause) {
      if ((cause as Error).name === 'AbortError') throw cause;
      if (cause instanceof StaticApiError) throw new ApiError(cause.message, cause.status);
      if (DEBUG) console.debug('[api] static sample data failed', path, cause);
      throw new ApiError('Could not load the sample data. Reload the page and try again.', 0);
    }
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/${path}`, init);
  } catch (cause) {
    if ((cause as Error).name === 'AbortError') throw cause;
    if (DEBUG) console.debug('[api] network failure', path, cause);
    throw new ApiError('Could not reach the server. Check that the API is running, then try again.', 0);
  }
  const body = await response.json().catch(() => null);
  if (DEBUG) console.debug('[api]', response.status, path, body);
  if (!response.ok) {
    const detail = Array.isArray(body?.detail) ? body.detail.map((d: { msg: string }) => d.msg).join('; ') : undefined;
    throw new ApiError(body?.message ?? detail ?? `The request failed (${response.status}).`, response.status);
  }
  return body as T;
}

export const post = <T,>(path: string, body: unknown) =>
  api<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'x-app-request': '1' }, body: JSON.stringify(body) });

export interface Loaded<T> { data?: T; error?: string; loading: boolean; retry: () => void }

/** Loads a path; pass null to wait. A newer path cancels the older request. */
export function useApi<T>(path: string | null): Loaded<T> {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    setState({ path: null });
    api<T>(path, { signal: controller.signal }).then(
      (data) => setState({ path, data }),
      (e: Error) => { if (e.name !== 'AbortError') setState({ path, error: e.message }); },
    );
    return () => controller.abort();
  }, [path, attempt]);
  const current = state.path === path;
  return {
    data: current ? state.data : undefined, error: current ? state.error : undefined,
    loading: !!path && !(current && (state.data !== undefined || state.error)), retry: () => setAttempt((n) => n + 1),
  };
}
