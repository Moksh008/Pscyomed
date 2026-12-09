import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronDown, ChevronUp, ListChecks, Loader2, XCircle } from 'lucide-react';
import { ACTIVE_JOB_STATUSES, api, errorMessage, type Job } from '../lib/api';
import { useAction } from '../lib/hooks';
import { dateTime, parseDate } from '../lib/format';
import { Button, Card, Empty, ErrorBox, Loading, ProgressBar, cx } from './ui';

const POLL_MS = 3000;

export const isActiveJob = (j: Job) => (ACTIVE_JOB_STATUSES as string[]).includes(j.status);

/**
 * Loads a project's background jobs and polls every ~3 s while any job is QUEUED/RUNNING.
 * `onProgress` fires when a job makes progress or finishes (use it to refresh items/stats).
 */
export function useProjectJobs(projectId: number, onProgress?: () => void) {
  const [jobs, setJobs] = useState<Job[] | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const prev = useRef<Map<number, string> | null>(null);
  const cb = useRef(onProgress);
  cb.current = onProgress;
  const seq = useRef(0);

  const load = useCallback(async () => {
    const id = ++seq.current;
    try {
      const list = await api.projectJobs(projectId);
      if (id !== seq.current) return;
      // signature: status + processed count per job
      const sig = new Map(list.map((j) => [j.id, `${j.status}:${j.done + j.failed + j.skipped}`]));
      const before = prev.current;
      if (before) {
        const changed = list.some((j) =>
          before.has(j.id)
            ? before.get(j.id) !== sig.get(j.id)
            : j.done + j.failed + j.skipped > 0 || !isActiveJob(j), // new job first seen with progress/already finished
        );
        if (changed) cb.current?.();
      }
      prev.current = sig;
      setJobs(list);
      setError(null);
    } catch (e) {
      if (id === seq.current) setError(errorMessage(e));
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    prev.current = null;
    setJobs(undefined);
    setLoading(true);
    void load();
  }, [load]);

  const anyActive = !!jobs?.some(isActiveJob);
  useEffect(() => {
    if (!anyActive) return;
    const t = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(t);
  }, [anyActive, load]);

  return { jobs, error, loading, reload: load, anyActive };
}

function fmtDuration(ms: number): string {
  if (!Number.isFinite(ms) || ms < 0) return '—';
  const s = Math.floor(ms / 1000);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return h ? `${h}h ${m}m` : m ? `${m}m ${sec.toString().padStart(2, '0')}s` : `${sec}s`;
}

/** Re-render every second while `active` so elapsed times tick. */
function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [active]);
  return now;
}

export function jobElapsed(j: Job, now: number): string {
  if (!j.started_at) return j.status === 'QUEUED' ? 'waiting to start' : '—';
  const start = parseDate(j.started_at).getTime();
  const end = j.finished_at ? parseDate(j.finished_at).getTime() : now;
  return fmtDuration(end - start);
}

const JOB_STATUS_STYLES: Record<string, string> = {
  QUEUED: 'bg-gray-700/40 text-gray-300 border-gray-600',
  RUNNING: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  COMPLETED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  FAILED: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  CANCELLED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
};

export function JobStatusBadge({ status }: { status: string }) {
  return (
    <span className={cx('inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-bold tracking-wide border whitespace-nowrap', JOB_STATUS_STYLES[status] ?? 'bg-gray-800 text-gray-400 border-gray-700')}>
      {status === 'RUNNING' && <Loader2 className="w-3 h-3 animate-spin" />}
      {status}
    </span>
  );
}

function JobCounts({ job }: { job: Job }) {
  return (
    <span className="text-[11px] text-gray-400">
      <span className="text-emerald-300 font-mono">{job.done}</span> done ·{' '}
      <span className={cx('font-mono', job.failed ? 'text-rose-300' : 'text-gray-400')}>{job.failed}</span> failed ·{' '}
      <span className="font-mono">{job.skipped}</span> skipped · of <span className="font-mono text-gray-200">{job.total}</span>
    </span>
  );
}

function JobRow({ job, instrumentName, now, onCancelled }: { job: Job; instrumentName?: string; now: number; onCancelled: () => void }) {
  const [open, setOpen] = useState(false);
  const cancel = useAction(async () => {
    if (!window.confirm(`Cancel job #${job.id}? Items already adapted keep their candidates.`)) return;
    await api.cancelJob(job.id);
    onCancelled();
  });
  const errors = job.errors ?? [];
  const active = isActiveJob(job);
  const processed = job.done + job.failed + job.skipped;
  return (
    <li className="p-3 rounded-xl bg-gray-900/60 border border-gray-800 space-y-2 text-xs">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 min-w-0">
          <JobStatusBadge status={job.status} />
          <span className="font-semibold text-white truncate">
            Job #{job.id} · {instrumentName ?? `instrument #${job.instrument_id}`}
          </span>
          {job.params?.force && <span className="text-[10px] text-amber-300">re-adapt</span>}
        </div>
        {active && (
          <Button variant="danger" onClick={() => void cancel.run()} busy={cancel.busy} className="px-2.5 py-1">
            <XCircle className="w-3.5 h-3.5" /> Cancel
          </Button>
        )}
      </div>
      <ProgressBar value={processed} max={job.total} />
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <JobCounts job={job} />
        <span className="text-[11px] text-gray-500" title={`Queued ${dateTime(job.created_at)}`}>
          {active ? 'elapsed' : 'took'} {jobElapsed(job, now)}
          {job.finished_at && ` · finished ${dateTime(job.finished_at)}`}
        </span>
      </div>
      <ErrorBox error={cancel.error} onDismiss={() => cancel.setError(null)} />
      {errors.length > 0 && (
        <div>
          <button onClick={() => setOpen((o) => !o)} className="text-[11px] text-rose-300 hover:underline inline-flex items-center gap-1">
            {open ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />} {errors.length} item error(s)
          </button>
          {open && (
            <ul className="mt-1.5 space-y-1">
              {errors.map((e, i) => (
                <li key={`${e.item_id}-${i}`} className="p-2 rounded-lg bg-rose-500/5 border border-rose-500/20 text-rose-100">
                  <span className="font-mono text-rose-300 mr-1.5">Item {e.item_number}</span>
                  <span className="break-words">{e.error}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </li>
  );
}

export function JobsPanel({ state, instrumentNames }: { state: ReturnType<typeof useProjectJobs>; instrumentNames: Record<number, string> }) {
  const { jobs, error, loading, reload, anyActive } = state;
  const now = useNow(anyActive);
  return (
    <Card
      title="Background jobs"
      icon={<ListChecks className="w-4 h-4 text-indigo-400" />}
      actions={anyActive ? <span className="text-[11px] text-indigo-300">auto-refreshing…</span> : <Button variant="ghost" onClick={() => void reload()}>Refresh</Button>}
    >
      <div className="space-y-3">
        <ErrorBox error={error} onRetry={() => void reload()} />
        {loading && !jobs ? (
          <Loading />
        ) : !jobs || jobs.length === 0 ? (
          <Empty title="No batch jobs yet">Use “Adapt all items” on an instrument to adapt every item in the background.</Empty>
        ) : (
          <ul className="space-y-2 max-h-[32rem] overflow-y-auto">
            {jobs.map((j) => (
              <JobRow key={j.id} job={j} instrumentName={instrumentNames[j.instrument_id]} now={now} onCancelled={() => void reload()} />
            ))}
          </ul>
        )}
        <p className="text-[11px] text-gray-500">Each item takes roughly 30–60 s with a local model, so large instruments can take many minutes.</p>
      </div>
    </Card>
  );
}

/** Compact banner for the workspace when a batch job is active. */
export function ActiveJobsBanner({ projectId, jobs, instrumentNames }: { projectId: number; jobs: Job[]; instrumentNames: Record<number, string> }) {
  const active = jobs.filter(isActiveJob);
  const now = useNow(active.length > 0);
  if (active.length === 0) return null;
  return (
    <div className="space-y-2">
      {active.map((j) => (
        <div key={j.id} className="p-3 rounded-xl border border-indigo-500/30 bg-indigo-500/10 text-xs text-indigo-100 space-y-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="flex items-center gap-2">
              <JobStatusBadge status={j.status} />
              Batch adaptation of <strong>{instrumentNames[j.instrument_id] ?? `instrument #${j.instrument_id}`}</strong> in progress — {j.done + j.failed + j.skipped}/{j.total} items
              · {jobElapsed(j, now)}
            </span>
            <Link to={`/projects/${projectId}`} className="text-indigo-300 hover:underline whitespace-nowrap">View jobs on project page →</Link>
          </div>
          <ProgressBar value={j.done + j.failed + j.skipped} max={j.total} />
        </div>
      ))}
    </div>
  );
}
