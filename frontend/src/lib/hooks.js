'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';
import { realtime } from './realtime';

/** Fetches `path` (or runs `fn`) and keeps {data, error, loading}; `reload()` refetches. */
export function useApi(source, deps = [], { enabled = true, query } = {}) {
  const [state, setState] = useState({ data: undefined, error: null, loading: enabled });
  const tick = useRef(0);
  const qKey = JSON.stringify(query || null);

  const load = useCallback(async () => {
    if (!enabled || !source) {
      setState((s) => ({ ...s, loading: false }));
      return;
    }
    const id = ++tick.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = typeof source === 'function' ? await source() : await api(source, { query });
      if (id === tick.current) setState({ data, error: null, loading: false });
    } catch (error) {
      if (id === tick.current) setState((s) => ({ ...s, error, loading: false }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, typeof source === 'function' ? null : source, qKey, ...deps]);

  useEffect(() => {
    load();
  }, [load]);

  const setData = useCallback((updater) => setState((s) => ({ ...s, data: typeof updater === 'function' ? updater(s.data) : updater })), []);
  return { ...state, reload: load, setData };
}

/** Wraps an async action with loading/error state. `run` resolves to the result or undefined on error. */
export function useAction(fn, { onSuccess, onError } = {}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const run = useCallback(
    async (...args) => {
      setLoading(true);
      setError(null);
      try {
        const out = await fnRef.current(...args);
        onSuccess?.(out, ...args);
        return out;
      } catch (err) {
        setError(err);
        onError?.(err);
        return undefined;
      } finally {
        setLoading(false);
      }
    },
    [onSuccess, onError],
  );
  return [run, { loading, error, setError }];
}

export const TERMINAL = new Set(['succeeded', 'failed', 'cancelled']);

/** Live job state: socket progress events, with HTTP polling as the fallback while it runs. */
export function useJob(jobId, { onDone } = {}) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      return undefined;
    }
    let alive = true;
    let timer = 0;
    let finished = false;
    const fetchJob = async () => {
      try {
        const j = await api(`/jobs/${jobId}`);
        if (!alive) return;
        setJob(j);
        setError(null);
        if (TERMINAL.has(j.status)) {
          if (!finished) {
            finished = true;
            doneRef.current?.(j);
          }
          return;
        }
      } catch (err) {
        if (alive) setError(err);
      }
      if (alive) timer = setTimeout(fetchJob, 4000);
    };
    fetchJob();
    realtime?.subscribeJob(jobId);
    const off = realtime?.on((msg) => {
      if (msg.job_id !== jobId) return;
      if (msg.type === 'job.progress') {
        setJob((j) => (j ? { ...j, progress_pct: msg.pct ?? j.progress_pct, status: msg.status || j.status } : j));
      } else if (msg.type === 'job.done') {
        clearTimeout(timer);
        fetchJob();
      }
    });
    return () => {
      alive = false;
      clearTimeout(timer);
      off?.();
    };
  }, [jobId]);

  return { job, error };
}

export function useLocalState(key, initial) {
  const [value, setValue] = useState(initial);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw !== null) setValue(JSON.parse(raw));
    } catch {
      /* ignore */
    }
  }, [key]);
  const set = useCallback(
    (v) => {
      setValue((prev) => {
        const next = typeof v === 'function' ? v(prev) : v;
        try {
          localStorage.setItem(key, JSON.stringify(next));
        } catch {
          /* ignore */
        }
        return next;
      });
    },
    [key],
  );
  return [value, set];
}
