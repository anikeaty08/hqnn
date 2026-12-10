'use client';

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '');
export const WS_URL = (process.env.NEXT_PUBLIC_WS_URL || API_URL.replace(/^http/, 'ws')) + '/ws';

const TOKEN_KEY = 'eb.session';
const listeners = new Set();

function read() {
  try {
    return JSON.parse(localStorage.getItem(TOKEN_KEY) || 'null');
  } catch {
    return null;
  }
}

export function getSession() {
  if (typeof window === 'undefined') return null;
  const s = read();
  if (!s?.token) return null;
  if (s.exp && s.exp * 1000 < Date.now()) {
    clearSession();
    return null;
  }
  return s;
}

export function setSession(session) {
  try {
    localStorage.setItem(TOKEN_KEY, JSON.stringify(session));
  } catch {
    /* storage blocked: the session lives for this tab only */
  }
  listeners.forEach((fn) => fn(session));
}

export function clearSession() {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
  listeners.forEach((fn) => fn(null));
}

export function onSession(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function qs(query) {
  if (!query) return '';
  const p = new URLSearchParams();
  Object.entries(query).forEach(([k, v]) => {
    if (v === undefined || v === null || v === '') return;
    if (Array.isArray(v)) v.forEach((x) => p.append(k, x));
    else p.append(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : '';
}

function describe(status, data) {
  if (data?.error?.message) return [data.error.code, data.error.message, data.error.details];
  if (Array.isArray(data?.detail)) {
    const first = data.detail[0];
    const where = (first?.loc || []).filter((x) => x !== 'body').join('.');
    return ['invalid', `${where ? `${where}: ` : ''}${first?.msg || 'invalid request'}`, data.detail];
  }
  if (typeof data?.detail === 'string') return ['error', data.detail];
  return ['error', status === 0 ? 'The API could not be reached.' : `Request failed (${status})`];
}

/** Calls the FastAPI backend. Returns parsed JSON, text, a Blob (`as: 'blob'`) or null for 204. */
export async function api(path, { method = 'GET', body, query, as, auth = true, signal } = {}) {
  const headers = { Accept: 'application/json' };
  const session = auth ? getSession() : null;
  if (session?.token) {
    if (session.kind === 'api_key') headers['X-API-Key'] = session.token;
    else headers.Authorization = `Bearer ${session.token}`;
  }
  let payload;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  let res;
  for (let attempt = 0; ; attempt++) {
    try {
      res = await fetch(`${API_URL}${path}${qs(query)}`, { method, headers, body: payload, signal });
    } catch (err) {
      if (err?.name === 'AbortError') throw err;
      throw new ApiError(0, 'network', 'The API could not be reached. Is the backend running?');
    }
    // Rate limited: wait as long as the server asks and try again (reads are safe to repeat; writes get one retry).
    if (res.status === 429 && attempt < (method === 'GET' ? 3 : 1) && (await res.clone().json().catch(() => null))?.error?.code === 'rate_limited') {
      const wait = Math.min(8000, (Number(res.headers.get('retry-after')) || 2 + attempt * 2) * 1000);
      await new Promise((r) => setTimeout(r, wait));
      continue;
    }
    break;
  }
  if (res.status === 401 && auth) {
    clearSession();
  }
  if (!res.ok) {
    let data = null;
    try {
      data = await res.json();
    } catch {
      /* non-JSON error body */
    }
    const [code, message, details] = describe(res.status, data);
    throw new ApiError(res.status, code, message, details);
  }
  if (res.status === 204) return null;
  if (as === 'blob') return res.blob();
  const type = res.headers.get('content-type') || '';
  if (as === 'text' || !type.includes('json')) return res.text();
  return res.json();
}

export async function download(path, { query, filename } = {}) {
  const blob = await api(path, { query, as: 'blob' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename || path.split('/').pop();
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Absolute URL for signed asset links the API returns as relative paths. */
export function assetUrl(u) {
  if (!u) return u;
  return /^https?:/.test(u) ? u : `${API_URL}${u.startsWith('/') ? '' : '/'}${u}`;
}
