/**
 * Where the app gets its data, chosen at build time.
 *
 * VITE_API_BASE_URL unset or empty  -> static preview: answers come from the JSON snapshot in
 *                                      public/sample-api (made by scripts/build_static_api.py).
 *                                      This is how the GitHub Pages site is built by default.
 * VITE_API_BASE_URL="/"              -> same-origin API at /api (the dev server proxies it to :8000).
 * VITE_API_BASE_URL="https://host"   -> a separately hosted API at https://host/api. That API must allow
 *                                      this site's origin (set CORS_ORIGINS on the API).
 *
 * In `npm run dev` the default is the local API, so the usual workflow does not change.
 */
const raw = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();
const configured = raw === undefined ? (import.meta.env.DEV ? '/' : '') : raw;

export const STATIC_MODE = configured === '';
/** Prefix for API calls, without a trailing slash: '' for same origin, or 'https://host'. */
export const API_BASE = configured.replace(/\/+$/, '');
/** Folder of the static snapshot, under the site's base path. */
export const SAMPLE_BASE = `${import.meta.env.BASE_URL}sample-api`;
