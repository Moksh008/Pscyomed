import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { AlertTriangle, Bot, ClipboardCheck, FileText, Flag, GitBranch, PenLine, Play, RefreshCw, UserPlus } from 'lucide-react';
import { api, ApiError, type Candidate, type ItemDetail, type ProjectDetail, type Run } from '../lib/api';
import { ActiveJobsBanner, useProjectJobs } from '../components/Jobs';
import { rememberProject, useAction, useAsync } from '../lib/hooks';
import { useAuth } from '../lib/auth';
import { dateTime, pct } from '../lib/format';
import {
  Button, Card, Disclaimer, Empty, ErrorBox, Loading, Notice, OriginBadge, PageHeader, Select, StatusBadge, Tabs, cx,
} from '../components/ui';
import { DiffViewer } from '../components/DiffViewer';
import { ScoreRadar } from '../components/ScoreRadar';
import { EvidenceDrawer } from '../components/EvidenceDrawer';
import { EditCandidateForm, ManualCandidateForm, ReviewForm, ReviewList, VersionHistory } from '../components/CandidateForms';

function sortCandidates(cs: Candidate[]): Candidate[] {
  const inactive = (c: Candidate) => (c.status === 'REJECTED' || c.status === 'SUPERSEDED' ? 1 : 0);
  return [...cs].sort(
    (a, b) =>
      inactive(a) - inactive(b) ||
      (a.rank ?? Number.MAX_SAFE_INTEGER) - (b.rank ?? Number.MAX_SAFE_INTEGER) ||
      b.version - a.version,
  );
}

function SignalsTable({ signals }: { signals: Record<string, unknown> }) {
  const entries = Object.entries(signals);
  if (entries.length === 0) return null;
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-gray-400 hover:text-white">Raw scoring signals ({entries.length})</summary>
      <table className="mt-2 w-full">
        <tbody>
          {entries.map(([k, v]) => (
            <tr key={k} className="border-b border-gray-800/60">
              <td className="py-1 pr-3 text-gray-400 font-mono">{k}</td>
              <td className="py-1 text-gray-200 font-mono break-all">{typeof v === 'number' ? (Number.isInteger(v) ? v : v.toFixed(3)) : JSON.stringify(v)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function RunInfo({ run }: { run: Run }) {
  return (
    <div className="space-y-2 text-xs">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <div className="p-2.5 rounded-lg bg-gray-900/60 border border-gray-800">
          <p className="text-gray-500">Provider</p>
          <p className="text-gray-200 font-mono break-all">{run.provider}</p>
        </div>
        <div className="p-2.5 rounded-lg bg-gray-900/60 border border-gray-800">
          <p className="text-gray-500">Model version</p>
          <p className="text-gray-200 font-mono break-all">{run.model_version}</p>
        </div>
        <div className="p-2.5 rounded-lg bg-gray-900/60 border border-gray-800" title="Machine-translation model used for the MT baseline and independent back-translations">
          <p className="text-gray-500">MT translator</p>
          <p className="text-gray-200 font-mono break-all">{run.translator || 'none'}</p>
        </div>
      </div>
      <p className="text-gray-500">Run #{run.id} · {dateTime(run.created_at)} · {run.target_language} · {run.target_population}</p>
      {run.critic_summary && (
        <p className="p-2.5 rounded-lg bg-gray-900/60 border border-gray-800 text-gray-300">
          <strong className="text-gray-400">Critic summary: </strong>
          {run.critic_summary}
        </p>
      )}
      <details>
        <summary className="cursor-pointer text-gray-400 hover:text-white">Prompt sent to the model</summary>
        <pre className="mt-2 p-3 rounded-lg bg-gray-950 border border-gray-800 text-[11px] text-gray-300 whitespace-pre-wrap max-h-80 overflow-y-auto">{run.prompt}</pre>
      </details>
    </div>
  );
}

type Panel = 'review' | 'edit' | 'history' | 'evidence' | 'run';

function CandidateView({ item, candidate, project, canReview, onChanged, onSelect }: {
  item: ItemDetail;
  candidate: Candidate;
  project: ProjectDetail['project'];
  canReview: boolean;
  onChanged: (selectId?: number) => void;
  onSelect: (id: number) => void;
}) {
  const [panel, setPanel] = useState<Panel>(canReview ? 'review' : 'evidence');
  const run = item.runs.find((r) => r.id === candidate.run_id) ?? null;
  const flags = candidate.score_details?.flags ?? [];
  const judge = candidate.score_details?.judge ?? null;
  const regen = useAction(async () => {
    const res = await api.regenerate(candidate.id);
    onChanged(res.candidates[0]?.id);
  });

  useEffect(() => {
    if (!canReview && (panel === 'review' || panel === 'edit')) setPanel('evidence');
  }, [canReview, panel]);

  const panels: { id: Panel; label: React.ReactNode }[] = [
    ...(canReview
      ? [
          { id: 'review' as const, label: <span className="inline-flex items-center gap-1"><ClipboardCheck className="w-3 h-3" /> Review</span> },
          { id: 'edit' as const, label: <span className="inline-flex items-center gap-1"><PenLine className="w-3 h-3" /> Edit → new version</span> },
        ]
      : []),
    { id: 'history', label: <span className="inline-flex items-center gap-1"><GitBranch className="w-3 h-3" /> Version history</span> },
    { id: 'evidence', label: <span className="inline-flex items-center gap-1"><FileText className="w-3 h-3" /> Evidence</span> },
    { id: 'run', label: <span className="inline-flex items-center gap-1"><Bot className="w-3 h-3" /> Run details</span> },
  ];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 flex-wrap text-xs">
          <span className="font-mono font-semibold px-2.5 py-1 rounded-lg bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">v{candidate.version}</span>
          {candidate.rank != null && <span className="text-gray-400">AI rank #{candidate.rank}</span>}
          <OriginBadge origin={candidate.origin} />
          <StatusBadge status={candidate.status} />
          {candidate.parent_id != null && <span className="text-gray-500">derived from candidate #{candidate.parent_id}</span>}
          {candidate.origin === 'AI' && candidate.confidence > 0 && <span className="text-gray-500">model confidence {pct(candidate.confidence)}</span>}
          {run && (
            <span className="text-gray-500 font-mono" title="Provider · model · MT translator of the run that produced this candidate">
              {run.provider} · {run.model_version}{run.translator ? ` · MT ${run.translator}` : ''}
            </span>
          )}
        </div>
        <Button onClick={() => void regen.run()} busy={regen.busy} title="Run the agents again for this item, feeding back expert reviews">
          <RefreshCw className="w-3.5 h-3.5" /> Regenerate with feedback
        </Button>
      </div>
      <ErrorBox error={regen.error} onDismiss={() => regen.setError(null)} />

      <DiffViewer
        originalText={item.original_text}
        adaptedText={candidate.adapted_text}
        backTranslation={candidate.back_translation}
        independentBackTranslation={candidate.independent_back_translation}
        sourceLanguage={project.source_language}
        targetLanguage={project.target_language}
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="space-y-4">
          <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800 space-y-1.5">
            <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase">Cultural rationale</p>
            <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-wrap">{candidate.cultural_rationale || <span className="text-gray-500">None provided.</span>}</p>
          </div>
          {candidate.risks.length > 0 && (
            <div className="p-4 rounded-xl bg-rose-500/5 border border-rose-500/30 space-y-1.5">
              <p className="text-[10px] font-bold tracking-wider text-rose-300 uppercase flex items-center gap-1"><AlertTriangle className="w-3 h-3" /> Risks noted by the generator</p>
              <ul className="list-disc pl-5 text-xs text-rose-100 space-y-0.5">
                {candidate.risks.map((r, i) => <li key={i}>{r}</li>)}
              </ul>
            </div>
          )}
          <div className="p-4 rounded-xl bg-amber-500/5 border border-amber-500/30 space-y-1.5">
            <p className="text-[10px] font-bold tracking-wider text-amber-300 uppercase flex items-center gap-1"><Flag className="w-3 h-3" /> Automated quality flags</p>
            {flags.length === 0 ? (
              <p className="text-xs text-gray-400">No automated flags raised. This does not replace expert review.</p>
            ) : (
              <ul className="list-disc pl-5 text-xs text-amber-100 space-y-0.5">
                {flags.map((f, i) => <li key={i}>{f}</li>)}
              </ul>
            )}
          </div>
          {judge && (
            <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800 space-y-1.5 text-xs">
              <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase">LLM critic verdict</p>
              <p className="text-gray-200 font-semibold">{judge.verdict}</p>
              {judge.issues.length > 0 && <ul className="list-disc pl-5 text-gray-300">{judge.issues.map((x, i) => <li key={i}>{x}</li>)}</ul>}
            </div>
          )}
          {candidate.critic_notes && (
            <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800 text-xs space-y-1">
              <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase">Critic notes</p>
              <p className="text-gray-300 whitespace-pre-wrap">{candidate.critic_notes}</p>
            </div>
          )}
          <SignalsTable signals={(candidate.score_details?.signals as Record<string, unknown>) ?? {}} />
        </div>
        <div className="p-4 rounded-xl bg-gray-900/40 border border-gray-800">
          <ScoreRadar candidate={candidate} />
        </div>
      </div>

      <div>
        <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase mb-2">Expert reviews ({candidate.reviews.length})</p>
        <ReviewList candidate={candidate} />
      </div>

      <div className="space-y-4">
        <Tabs value={panel} onChange={setPanel} tabs={panels} />
        {!canReview && (
          <Notice>Your role (AI researcher) can view candidates but cannot review or edit them.</Notice>
        )}
        <div className="p-4 rounded-xl bg-gray-900/40 border border-gray-800">
          {panel === 'review' && canReview && <ReviewForm key={candidate.id} candidate={candidate} onSubmitted={(c) => onChanged(c.id)} />}
          {panel === 'edit' && canReview && (
            <EditCandidateForm key={candidate.id} candidate={candidate} onSaved={(c) => onChanged(c.id)} onCancel={() => setPanel('review')} />
          )}
          {panel === 'history' && <VersionHistory candidateId={candidate.id} onSelect={onSelect} />}
          {panel === 'evidence' &&
            (run ? (
              <EvidenceDrawer docs={run.evidence} citedIds={candidate.evidence_ids} />
            ) : candidate.evidence_ids.length > 0 ? (
              <p className="text-xs text-gray-400">Expert version citing: {candidate.evidence_ids.join(', ')} (see the parent AI run for full documents).</p>
            ) : (
              <p className="text-xs text-gray-500">This version was authored by an expert; no retrieval run is attached.</p>
            ))}
          {panel === 'run' && (run ? <RunInfo run={run} /> : <p className="text-xs text-gray-500">No AI run is attached to this expert-authored version.</p>)}
        </div>
      </div>
    </div>
  );
}

function ItemPanel({ itemId, project, canReview, onItemChanged, refreshTick }: {
  itemId: number;
  project: ProjectDetail['project'];
  canReview: boolean;
  onItemChanged: () => void;
  /** Incremented when a background job makes progress, so the open item picks up new candidates. */
  refreshTick: number;
}) {
  const item = useAsync(() => api.getItem(itemId), [itemId]);
  const reloadItem = item.reload;
  useEffect(() => {
    if (refreshTick > 0) void reloadItem();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshTick]);
  const [selected, setSelected] = useState<number | null>(null);
  const [numCandidates, setNumCandidates] = useState<number | ''>('');
  const [unsupported, setUnsupported] = useState<string | null>(null);
  const [manualOpen, setManualOpen] = useState(false);

  useEffect(() => {
    setSelected(null);
    setUnsupported(null);
    setManualOpen(false);
  }, [itemId]);

  const refresh = async (selectId?: number) => {
    await item.reload();
    if (selectId) setSelected(selectId);
    onItemChanged();
  };

  const adapt = useAction(async () => {
    setUnsupported(null);
    try {
      const res = await api.adaptItem(itemId, numCandidates || undefined);
      await refresh(res.candidates[0]?.id);
    } catch (e) {
      if (e instanceof ApiError && e.code === 'provider_unsupported') {
        setUnsupported(e.message);
        return;
      }
      throw e;
    }
  });

  const candidates = useMemo(() => sortCandidates(item.data?.candidates ?? []), [item.data]);
  const current = candidates.find((c) => c.id === selected) ?? candidates[0] ?? null;

  if (item.loading && !item.data) return <Loading label="Loading item…" />;
  if (item.error && !item.data) return <ErrorBox error={item.error} onRetry={item.reload} />;
  if (!item.data) return null;
  const it = item.data;

  return (
    <div className="space-y-5">
      <Card>
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-4 flex-wrap">
            <div className="min-w-0">
              <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase">Item {it.item_number}{it.construct && ` · ${it.construct}`}</p>
              <p className="text-lg font-semibold text-white mt-1">{it.original_text}</p>
              {it.response_options && it.response_options.length > 0 && (
                <p className="text-xs text-gray-500 mt-1">Response options: {it.response_options.join(' · ')}</p>
              )}
            </div>
            <div className="flex items-center gap-2">
              <Select
                aria-label="Number of candidates"
                className="w-auto text-xs"
                value={numCandidates}
                onChange={(e) => setNumCandidates(e.target.value ? Number(e.target.value) : '')}
              >
                <option value="">Default # candidates</option>
                {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} candidate{n > 1 ? 's' : ''}</option>)}
              </Select>
              <Button variant="primary" busy={adapt.busy} onClick={() => void adapt.run()}>
                <Play className="w-3.5 h-3.5" /> {candidates.length ? 'Run adaptation again' : 'Run AI adaptation'}
              </Button>
              {canReview && (
                <Button onClick={() => setManualOpen((o) => !o)}>
                  <UserPlus className="w-3.5 h-3.5" /> Add expert translation
                </Button>
              )}
            </div>
          </div>
          {adapt.busy && <p className="text-xs text-indigo-300">Agents are retrieving evidence, generating candidates and scoring them… this can take a while.</p>}
          <ErrorBox error={adapt.error} onDismiss={() => adapt.setError(null)} />
          {unsupported && (
            <div className="space-y-3 p-4 rounded-xl border border-amber-500/40 bg-amber-500/5">
              <p className="text-sm text-amber-200 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>
                  <strong>The AI provider cannot adapt this item.</strong> {unsupported}
                </span>
              </p>
              {canReview ? (
                <ManualCandidateForm
                  itemId={itemId}
                  intro={<p className="text-xs text-gray-400">Add an expert translation manually; it will be scored by the reward engine and can then be reviewed.</p>}
                  onCreated={(c) => {
                    setUnsupported(null);
                    void refresh(c.id);
                  }}
                />
              ) : (
                <p className="text-xs text-gray-400">A reviewer (researcher, clinician or linguist) needs to add an expert translation for this item.</p>
              )}
            </div>
          )}
          {manualOpen && !unsupported && canReview && (
            <div className="p-4 rounded-xl border border-gray-800 bg-gray-900/40">
              <ManualCandidateForm
                itemId={itemId}
                onCancel={() => setManualOpen(false)}
                onCreated={(c) => {
                  setManualOpen(false);
                  void refresh(c.id);
                }}
              />
            </div>
          )}
        </div>
      </Card>

      {candidates.length === 0 ? (
        !unsupported && <Empty title="No adaptation candidates yet">Run the AI adaptation to generate ranked candidates, or add an expert translation.</Empty>
      ) : (
        <Card>
          <div className="space-y-5">
            <div className="flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label="Candidates">
              {candidates.map((c) => (
                <button
                  key={c.id}
                  role="tab"
                  aria-selected={current?.id === c.id}
                  onClick={() => setSelected(c.id)}
                  className={cx(
                    'shrink-0 text-left px-3 py-2 rounded-xl border text-xs transition-all',
                    current?.id === c.id ? 'bg-indigo-600/20 border-indigo-500 text-white' : 'bg-gray-900/60 border-gray-800 text-gray-400 hover:border-gray-600',
                    (c.status === 'REJECTED' || c.status === 'SUPERSEDED') && 'opacity-60',
                  )}
                >
                  <div className="flex items-center gap-1.5 font-semibold">
                    {c.rank != null ? `#${c.rank}` : '—'} · v{c.version}
                    <OriginBadge origin={c.origin} />
                  </div>
                  <div className="flex items-center gap-1.5 mt-1">
                    <StatusBadge status={c.status} />
                    <span className="font-mono">{pct(c.total_reward)}</span>
                  </div>
                </button>
              ))}
            </div>
            {current && (
              <CandidateView
                key={current.id}
                item={it}
                candidate={current}
                project={project}
                canReview={canReview}
                onChanged={(id) => void refresh(id)}
                onSelect={setSelected}
              />
            )}
          </div>
        </Card>
      )}
    </div>
  );
}

export default function WorkspacePage() {
  const { id = '' } = useParams();
  const projectId = Number(id);
  const [params, setParams] = useSearchParams();
  const { canReview } = useAuth();
  const detail = useAsync(() => api.getProject(projectId), [projectId], Number.isFinite(projectId));
  const p = detail.data?.project;
  const [jobTick, setJobTick] = useState(0);
  const jobs = useProjectJobs(projectId, () => {
    void detail.reload();
    setJobTick((t) => t + 1);
  });
  const instrumentNames = useMemo(
    () => Object.fromEntries((detail.data?.instruments ?? []).map((i) => [i.id, i.name])) as Record<number, string>,
    [detail.data],
  );

  useEffect(() => {
    if (p) rememberProject(p.id, p.name);
  }, [p]);

  const allItems = useMemo(
    () => (detail.data?.instruments ?? []).flatMap((inst) => inst.items.map((it) => ({ ...it, instrument: inst.name }))),
    [detail.data],
  );
  const itemParam = Number(params.get('item'));
  const selectedId = allItems.some((i) => i.id === itemParam) ? itemParam : allItems[0]?.id;
  const selectItem = (itemId: number) => setParams({ item: String(itemId) }, { replace: true });

  if (!Number.isFinite(projectId)) return <ErrorBox error="Invalid project id." />;
  if (detail.loading && !detail.data) return <Loading label="Loading workspace…" />;
  if (detail.error && !detail.data) return <ErrorBox error={detail.error} onRetry={detail.reload} />;
  if (!detail.data || !p) return null;

  return (
    <div className="space-y-5 max-w-[1500px]">
      <PageHeader
        title="Item workspace"
        subtitle={
          <span>
            <Link to={`/projects/${p.id}`} className="text-indigo-400 hover:underline">{p.name}</Link> · {p.source_language} → {p.target_language} · {p.target_population}
          </span>
        }
      />
      <Disclaimer text={detail.data.disclaimer} />
      {jobs.jobs && <ActiveJobsBanner projectId={p.id} jobs={jobs.jobs} instrumentNames={instrumentNames} />}

      {allItems.length === 0 ? (
        <Empty title="This project has no items yet">
          <Link to={`/projects/${p.id}`} className="text-indigo-400 underline">Add an instrument</Link> on the project page first.
        </Empty>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[300px_minmax(0,1fr)] gap-5 items-start">
          <aside className="glass-card rounded-2xl border border-gray-800 p-3 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] overflow-y-auto">
            {detail.data.instruments.map((inst) => (
              <div key={inst.id} className="mb-3">
                <p className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-gray-500 truncate">{inst.name}</p>
                <ul className="space-y-1">
                  {inst.items.map((it) => (
                    <li key={it.id}>
                      <button
                        onClick={() => selectItem(it.id)}
                        className={cx(
                          'w-full text-left px-2.5 py-2 rounded-xl text-xs border transition-all',
                          selectedId === it.id ? 'bg-indigo-600/20 border-indigo-500/60 text-white' : 'border-transparent text-gray-300 hover:bg-gray-800/60',
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-gray-500">#{it.item_number}</span>
                          <StatusBadge status={it.status} />
                        </div>
                        <p className="mt-1 line-clamp-2">{it.original_text}</p>
                        {it.candidate_count > 0 && (
                          <p className="mt-0.5 text-[10px] text-gray-500">{it.candidate_count} candidate(s) · best {pct(it.best_reward)}</p>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </aside>
          <div className="min-w-0">
            {selectedId != null && (
              <ItemPanel
                key={selectedId}
                itemId={selectedId}
                project={p}
                canReview={canReview}
                onItemChanged={() => void detail.reload()}
                refreshTick={jobTick}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
