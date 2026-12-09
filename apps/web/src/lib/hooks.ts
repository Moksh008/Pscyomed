import { useCallback, useEffect, useRef, useState, type DependencyList, type Dispatch, type SetStateAction } from 'react';
import { errorMessage } from './api';

export interface AsyncState<T> {
  data: T | undefined;
  error: string | null;
  loading: boolean;
  reload: () => Promise<void>;
  setData: Dispatch<SetStateAction<T | undefined>>;
}

/** Load data on mount / when deps change. Ignores responses from stale requests. */
export function useAsync<T>(fn: () => Promise<T>, deps: DependencyList, enabled = true): AsyncState<T> {
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(enabled);
  const seq = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);

  const reload = useCallback(async () => {
    if (!enabled) return;
    const id = ++seq.current;
    setLoading(true);
    setError(null);
    try {
      const result = await run();
      if (id === seq.current) setData(result);
    } catch (e) {
      if (id === seq.current) setError(errorMessage(e));
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, [run, enabled]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { data, error, loading, reload, setData };
}

/** Wrap a mutation with busy + error state. */
export function useAction<A extends unknown[], R>(fn: (...args: A) => Promise<R>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(
    async (...args: A): Promise<R | undefined> => {
      setBusy(true);
      setError(null);
      try {
        return await fn(...args);
      } catch (e) {
        setError(errorMessage(e));
        return undefined;
      } finally {
        setBusy(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [fn],
  );
  return { run, busy, error, setError };
}

const LAST_PROJECT_KEY = 'indopsyche.lastProject';

export function rememberProject(id: number | string, name?: string) {
  try {
    localStorage.setItem(LAST_PROJECT_KEY, JSON.stringify({ id: Number(id), name: name ?? null }));
    window.dispatchEvent(new Event('indopsyche:project'));
  } catch {
    /* storage unavailable */
  }
}

export function getLastProject(): { id: number; name: string | null } | null {
  try {
    const raw = localStorage.getItem(LAST_PROJECT_KEY);
    if (!raw) return null;
    const v = JSON.parse(raw);
    return typeof v?.id === 'number' && Number.isFinite(v.id) ? v : null;
  } catch {
    return null;
  }
}

export function forgetProject() {
  localStorage.removeItem(LAST_PROJECT_KEY);
  window.dispatchEvent(new Event('indopsyche:project'));
}

export function useLastProject() {
  const [p, setP] = useState(getLastProject);
  useEffect(() => {
    const on = () => setP(getLastProject());
    window.addEventListener('indopsyche:project', on);
    window.addEventListener('storage', on);
    return () => {
      window.removeEventListener('indopsyche:project', on);
      window.removeEventListener('storage', on);
    };
  }, []);
  return p;
}
