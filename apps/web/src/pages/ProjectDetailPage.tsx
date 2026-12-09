import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  BarChart3, BrainCircuit, ClipboardPaste, Download, FileUp, History, Languages, Layers, Package, PlayCircle, Trash2, UserPlus, Users,
} from 'lucide-react';
import { api, type InstrumentOut, type Job, type ProjectDetail, type ProjectInstrument } from '../lib/api';
import { JobsPanel, isActiveJob, useProjectJobs } from '../components/Jobs';
import { rememberProject, useAction, useAsync } from '../lib/hooks';
import { useAuth } from '../lib/auth';
import { dateTime, pct } from '../lib/format';
import {
  Button, Card, Disclaimer, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, ProgressBar, Select, Stat,
  StatusBadge, Tabs, TextArea,
} from '../components/ui';

const ACCEPTED = '.pdf,.docx,.txt,.csv,.json';
const PROJECT_STATUSES = ['DRAFT', 'ADAPTING', 'REVIEWING', 'PILOT_TESTING', 'COMPLETED'];

// ------------------------------------------------------------------ add instrument
function AddInstrument({ projectId, onAdded }: { projectId: number; onAdded: (inst: InstrumentOut) => void }) {
  const [mode, setMode] = useState<'upload' | 'paste' | 'sample'>('upload');
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const [construct, setConstruct] = useState('');
  const [license, setLicense] = useState('');
  const [text, setText] = useState('');
  const [result, setResult] = useState<InstrumentOut | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const submit = useAction(async () => {
    let inst: InstrumentOut;
    if (mode === 'upload') {
      if (!file) throw new Error('Choose a file to upload.');
      inst = await api.uploadInstrument(projectId, file, { name: name.trim(), construct: construct.trim(), license: license.trim() });
    } else if (mode === 'paste') {
      if (!text.trim()) throw new Error('Paste the instrument items first.');
      inst = await api.createInstrument(projectId, {
        name: name.trim() || 'Pasted instrument',
        construct: construct.trim() || null,
        license: license.trim() || null,
        raw_text: text,
      });
    } else {
      inst = await api.addSampleInstrument(projectId);
    }
    setResult(inst);
    setFile(null);
    setText('');
    setName('');
    if (fileRef.current) fileRef.current.value = '';
    onAdded(inst);
  });

  return (
    <Card title="Add instrument" icon={<Package className="w-4 h-4 text-indigo-400" />}>
      <div className="space-y-4">
        <Tabs
          value={mode}
          onChange={(m) => {
            setMode(m);
            submit.setError(null);
          }}
          tabs={[
            { id: 'upload', label: 'Upload file' },
            { id: 'paste', label: 'Paste text' },
            { id: 'sample', label: 'Sample GAD-7' },
          ]}
        />
        {mode !== 'sample' ? (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <Field label="Instrument name" hint={mode === 'upload' ? 'Defaults to the detected title' : undefined}>
              <Input maxLength={255} value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="Construct">
              <Input maxLength={255} value={construct} onChange={(e) => setConstruct(e.target.value)} placeholder="Defaults to project construct" />
            </Field>
            <Field label="License / permission">
              <Input maxLength={255} value={license} onChange={(e) => setLicense(e.target.value)} placeholder="e.g. Public domain" />
            </Field>
          </div>
        ) : (
          <Notice>
            Adds the public-domain <strong>GAD-7</strong> (Spitzer et al., 2006; 7 items, 0–3 response scale) as a starting instrument.
          </Notice>
        )}
        {mode === 'upload' && (
          <Field label="Instrument file" hint="PDF, DOCX, TXT, CSV or JSON. Items are extracted on the server; check the result below.">
            <input
              ref={fileRef}
              type="file"
              accept={ACCEPTED}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs text-gray-300 file:mr-3 file:px-3 file:py-2 file:rounded-lg file:border-0 file:bg-indigo-600 file:text-white file:font-semibold hover:file:bg-indigo-500"
            />
          </Field>
        )}
        {mode === 'paste' && (
          <Field label="Items" hint="One item per line, optionally numbered (e.g. “1. Feeling nervous, anxious or on edge”).">
            <TextArea rows={7} value={text} onChange={(e) => setText(e.target.value)} maxLength={200000} />
          </Field>
        )}
        <ErrorBox error={submit.error} onDismiss={() => submit.setError(null)} />
        {result && (
          <Notice tone="success">
            Added <strong>{result.name}</strong> with {result.items.length} item(s).
            {result.warnings.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-amber-200">
                {result.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            )}
          </Notice>
        )}
        <div className="flex justify-end">
          <Button variant="primary" busy={submit.busy} onClick={() => void submit.run()}>
            {mode === 'upload' ? <FileUp className="w-3.5 h-3.5" /> : mode === 'paste' ? <ClipboardPaste className="w-3.5 h-3.5" /> : <Package className="w-3.5 h-3.5" />}
            {mode === 'upload' ? 'Upload & extract items' : mode === 'paste' ? 'Parse & add items' : 'Add GAD-7'}
          </Button>
        </div>
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ instrument card
function AdaptAllControls({ inst, activeJob, onQueued }: { inst: ProjectInstrument; activeJob: Job | undefined; onQueued: () => void }) {
  const [force, setForce] = useState(false);
  const pending = inst.items.filter((it) => it.candidate_count === 0).length;
  const queue = useAction(async () => {
    await api.adaptAll(inst.id, { force });
    onQueued();
  });
  const noWork = !force && pending === 0;
  return (
    <div className="p-3 rounded-xl bg-indigo-950/20 border border-indigo-800/40 space-y-2 text-xs">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <Button
            variant="primary"
            onClick={() => void queue.run()}
            busy={queue.busy}
            disabled={!!activeJob || inst.items.length === 0 || noWork}
            title={activeJob ? `Job #${activeJob.id} is already running for this instrument` : noWork ? 'Every item already has candidates; tick “re-adapt” to run again' : undefined}
          >
            <PlayCircle className="w-3.5 h-3.5" /> Adapt all items
          </Button>
        </div>
        <label className="flex items-center gap-2 text-gray-300 cursor-pointer select-none">
          <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} className="accent-indigo-500" />
          Re-adapt items that already have candidates
        </label>
      </div>
      <p className="text-[11px] text-gray-500">
        {activeJob
          ? `Job #${activeJob.id} is ${activeJob.status.toLowerCase()} for this instrument — see Background jobs.`
          : force
            ? `Queues a background job for all ${inst.items.length} item(s).`
            : `Queues a background job for the ${pending} item(s) without candidates (others are skipped).`}
      </p>
      <ErrorBox error={queue.error} onDismiss={() => queue.setError(null)} />
    </div>
  );
}

function InstrumentCard({ projectId, inst, canDelete, onChanged, activeJob, onJobQueued }: {
  projectId: number;
  inst: ProjectInstrument;
  canDelete: boolean;
  onChanged: () => void;
  activeJob: Job | undefined;
  onJobQueued: () => void;
}) {
  const translate = useAction(async () => {
    await api.translateOptions(inst.id);
    onChanged();
  });
  const remove = useAction(async () => {
    if (!window.confirm(`Delete instrument "${inst.name}" and all its items, candidates and reviews? This cannot be undone.`)) return;
    await api.deleteInstrument(inst.id);
    onChanged();
  });

  return (
    <Card
      title={
        <span>
          {inst.name} <span className="text-xs font-normal text-gray-500">v{inst.version}</span>
        </span>
      }
      actions={
        <>
          <Button onClick={() => void translate.run()} busy={translate.busy}>
            <Languages className="w-3.5 h-3.5" /> {inst.translated_response_options ? 'Re-translate options' : 'Translate response options'}
          </Button>
          {canDelete && (
            <Button variant="danger" onClick={() => void remove.run()} busy={remove.busy} aria-label="Delete instrument">
              <Trash2 className="w-3.5 h-3.5" />
            </Button>
          )}
        </>
      }
    >
      <div className="space-y-4">
        <div className="text-xs text-gray-400 flex flex-wrap gap-x-4 gap-y-1">
          {inst.construct && <span>Construct: <span className="text-gray-200">{inst.construct}</span></span>}
          {inst.license && <span>License: <span className="text-gray-200">{inst.license}</span></span>}
        </div>
        <ErrorBox error={translate.error || remove.error} />
        <AdaptAllControls inst={inst} activeJob={activeJob} onQueued={onJobQueued} />
        {inst.response_options && inst.response_options.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-gray-900/60 border border-gray-800">
              <p className="text-[10px] font-bold uppercase tracking-wider text-gray-500 mb-1.5">Response options</p>
              <ol className="space-y-0.5 text-gray-300">
                {inst.response_options.map((o, i) => (
                  <li key={i}>{i}. {o}</li>
                ))}
              </ol>
            </div>
            <div className="p-3 rounded-xl bg-indigo-950/20 border border-indigo-800/40">
              <p className="text-[10px] font-bold uppercase tracking-wider text-indigo-400 mb-1.5">Translated options (AI draft — needs expert check)</p>
              {inst.translated_response_options ? (
                <ol className="space-y-0.5 text-emerald-200">
                  {inst.translated_response_options.map((o, i) => (
                    <li key={i}>{i}. {o}</li>
                  ))}
                </ol>
              ) : (
                <p className="text-gray-500">Not translated yet.</p>
              )}
            </div>
          </div>
        )}
        {inst.items.length === 0 ? (
          <Empty title="No items extracted" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-gray-500 border-b border-gray-800">
                  <th className="py-2 pr-3 font-semibold">#</th>
                  <th className="py-2 pr-3 font-semibold">Original item</th>
                  <th className="py-2 pr-3 font-semibold">Status</th>
                  <th className="py-2 pr-3 font-semibold text-right">Candidates</th>
                  <th className="py-2 pr-3 font-semibold text-right">Best AI reward</th>
                  <th className="py-2 font-semibold" />
                </tr>
              </thead>
              <tbody>
                {inst.items.map((it) => (
                  <tr key={it.id} className="border-b border-gray-800/60 hover:bg-gray-800/30">
                    <td className="py-2 pr-3 font-mono text-gray-400">{it.item_number}</td>
                    <td className="py-2 pr-3 text-gray-200">{it.original_text}</td>
                    <td className="py-2 pr-3"><StatusBadge status={it.status} /></td>
                    <td className="py-2 pr-3 text-right font-mono">{it.candidate_count}</td>
                    <td className="py-2 pr-3 text-right font-mono">{pct(it.best_reward)}</td>
                    <td className="py-2 text-right">
                      <Link to={`/projects/${projectId}/workspace?item=${it.id}`} className="text-indigo-400 hover:underline whitespace-nowrap">
                        Open →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ members
function MembersCard({ projectId, ownerId, canManage }: { projectId: number; ownerId: number; canManage: boolean }) {
  const members = useAsync(() => api.listMembers(projectId), [projectId]);
  const [email, setEmail] = useState('');
  const add = useAction(async () => {
    await api.addMember(projectId, email.trim());
    setEmail('');
    await members.reload();
  });
  const remove = useAction(async (userId: number) => {
    await api.removeMember(projectId, userId);
    await members.reload();
  });

  return (
    <Card title="Team members" icon={<Users className="w-4 h-4 text-indigo-400" />}>
      <div className="space-y-3">
        <ErrorBox error={members.error} onRetry={members.reload} />
        {members.loading && !members.data ? (
          <Loading />
        ) : (
          <ul className="space-y-2">
            {(members.data ?? []).map((m) => (
              <li key={m.user_id} className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-gray-900/60 border border-gray-800 text-xs">
                <div className="min-w-0">
                  <p className="font-semibold text-white truncate">
                    {m.full_name} {m.user_id === ownerId && <span className="text-[10px] text-amber-300 ml-1">OWNER</span>}
                  </p>
                  <p className="text-gray-500 truncate">{m.email} · {m.role}</p>
                </div>
                {canManage && m.user_id !== ownerId && (
                  <Button variant="ghost" onClick={() => void remove.run(m.user_id)} disabled={remove.busy} aria-label={`Remove ${m.full_name}`}>
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
        {canManage && (
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void add.run();
            }}
          >
            <Input type="email" required placeholder="colleague@institution.org" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Button type="submit" variant="primary" busy={add.busy}>
              <UserPlus className="w-3.5 h-3.5" /> Add
            </Button>
          </form>
        )}
        {canManage && <p className="text-[11px] text-gray-500">Colleagues must register before they can be added.</p>}
        <ErrorBox error={add.error || remove.error} />
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ exports
type ExportKind = 'json' | 'csv' | 'markdown' | 'preferences' | 'sft' | 'dpo';

function ExportsCard({ projectId }: { projectId: number }) {
  const [trainingInfo, setTrainingInfo] = useState<{ kind: 'sft' | 'dpo'; count: number | null } | null>(null);
  const dl = useAction(async (kind: ExportKind) => {
    setTrainingInfo(null);
    if (kind === 'preferences') await api.downloadPreferences(projectId);
    else if (kind === 'sft' || kind === 'dpo') setTrainingInfo({ kind, count: await api.downloadTrainingData(projectId, kind) });
    else await api.downloadReport(projectId, kind);
  });
  const [which, setWhich] = useState<string | null>(null);
  const btn = (kind: ExportKind, label: string) => (
    <Button
      busy={dl.busy && which === kind}
      disabled={dl.busy}
      onClick={() => {
        setWhich(kind);
        void dl.run(kind);
      }}
    >
      <Download className="w-3.5 h-3.5" /> {label}
    </Button>
  );
  return (
    <Card title="Exports" icon={<Download className="w-4 h-4 text-indigo-400" />}>
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2">
          {btn('markdown', 'Report (Markdown)')}
          {btn('csv', 'Items (CSV)')}
          {btn('json', 'Full report (JSON)')}
          {btn('preferences', 'Preference pairs (JSONL)')}
        </div>
        <p className="text-[11px] text-gray-500">
          Reports include final adaptations, full version history, expert reviews, validity and pilot statistics, and the research-use disclaimer.
          Preference pairs (for DPO-style training) are derived from expert ratings.
        </p>
        <div className="pt-3 border-t border-gray-800 space-y-2">
          <p className="text-xs font-semibold text-gray-200 flex items-center gap-1.5">
            <BrainCircuit className="w-3.5 h-3.5 text-indigo-400" /> Training data
          </p>
          <div className="flex flex-wrap gap-2">
            {btn('sft', 'SFT dataset (JSONL)')}
            {btn('dpo', 'DPO preference pairs (JSONL)')}
          </div>
          <p className="text-[11px] text-gray-500">
            Built from expert-approved adaptations and reviews; these files feed the free local LoRA (SFT) and DPO fine-tuning scripts in <code className="text-gray-400">training/</code>.
          </p>
          {trainingInfo && trainingInfo.count !== null && (
            trainingInfo.count === 0 ? (
              <Notice tone="warning">
                The {trainingInfo.kind.toUpperCase()} file is empty: {trainingInfo.kind === 'sft' ? 'approve some adaptations first' : 'it needs items with at least two expert-rated candidates whose overall ratings differ by 1 point or more (an approved version counts as top-rated)'}.
              </Notice>
            ) : (
              <p className="text-[11px] text-emerald-300">Downloaded {trainingInfo.count} {trainingInfo.kind.toUpperCase()} record(s).</p>
            )
          )}
        </div>
        <ErrorBox error={dl.error} onDismiss={() => dl.setError(null)} />
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ audit
function AuditCard({ projectId }: { projectId: number }) {
  const [open, setOpen] = useState(false);
  const audit = useAsync(() => api.audit(projectId, 200), [projectId], open);
  return (
    <Card
      title="Audit log"
      icon={<History className="w-4 h-4 text-indigo-400" />}
      actions={
        <Button onClick={() => (open ? void audit.reload() : setOpen(true))} busy={open && audit.loading}>
          {open ? 'Refresh' : 'Show audit log'}
        </Button>
      }
    >
      {!open ? (
        <p className="text-xs text-gray-500">Every adaptation run, edit, review and export is recorded for traceability.</p>
      ) : audit.error ? (
        <ErrorBox error={audit.error} onRetry={audit.reload} />
      ) : !audit.data ? (
        <Loading />
      ) : audit.data.length === 0 ? (
        <Empty title="No audit entries yet" />
      ) : (
        <div className="overflow-x-auto max-h-96 overflow-y-auto">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-[#151C2C]">
              <tr className="text-left text-gray-500 border-b border-gray-800">
                <th className="py-2 pr-3">When</th>
                <th className="py-2 pr-3">User</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Entity</th>
                <th className="py-2">Details</th>
              </tr>
            </thead>
            <tbody>
              {audit.data.map((a) => (
                <tr key={a.id} className="border-b border-gray-800/60 align-top">
                  <td className="py-1.5 pr-3 whitespace-nowrap text-gray-400">{dateTime(a.created_at)}</td>
                  <td className="py-1.5 pr-3 font-mono text-gray-400">{a.user_id ?? '—'}</td>
                  <td className="py-1.5 pr-3 text-indigo-300 font-semibold">{a.action}</td>
                  <td className="py-1.5 pr-3 text-gray-300 whitespace-nowrap">
                    {a.entity_type}
                    {a.entity_id != null && ` #${a.entity_id}`}
                  </td>
                  <td className="py-1.5 font-mono text-[10px] text-gray-500 break-all">
                    {Object.keys(a.details ?? {}).length ? JSON.stringify(a.details) : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

// ------------------------------------------------------------------ page
export default function ProjectDetailPage() {
  const { id = '' } = useParams();
  const projectId = Number(id);
  const navigate = useNavigate();
  const { user } = useAuth();
  const detail = useAsync<ProjectDetail>(() => api.getProject(projectId), [projectId], Number.isFinite(projectId));
  const p = detail.data?.project;

  useEffect(() => {
    if (p) rememberProject(p.id, p.name);
  }, [p]);

  const canManage = !!user && !!p && (user.role === 'ADMIN' || user.id === p.owner_id);
  const jobs = useProjectJobs(projectId, () => void detail.reload());
  const instrumentNames = useMemo(
    () => Object.fromEntries((detail.data?.instruments ?? []).map((i) => [i.id, i.name])) as Record<number, string>,
    [detail.data],
  );

  const updateStatus = useAction(async (status: string) => {
    await api.updateProject(projectId, { status });
    await detail.reload();
  });
  const del = useAction(async () => {
    if (!p || !window.confirm(`Permanently delete project "${p.name}" and all its data?`)) return;
    await api.deleteProject(projectId);
    navigate('/projects');
  });

  if (!Number.isFinite(projectId)) return <ErrorBox error="Invalid project id." />;
  if (detail.loading && !detail.data) return <Loading label="Loading project…" />;
  if (detail.error && !detail.data) return <ErrorBox error={detail.error} onRetry={detail.reload} />;
  if (!detail.data || !p) return null;

  const s = p.stats;
  const instruments = detail.data.instruments;

  return (
    <div className="space-y-6 max-w-7xl">
      <PageHeader
        title={p.name}
        subtitle={
          <span>
            {p.source_language} → <span className="text-indigo-300">{p.target_language}</span> · {p.target_population} · {p.region}
            {p.construct && <> · {p.construct}</>}
          </span>
        }
        actions={
          <>
            <Link to={`/projects/${p.id}/workspace`} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-indigo-600 to-purple-600 text-white">
              <Layers className="w-3.5 h-3.5" /> Item workspace
            </Link>
            <Link to={`/projects/${p.id}/psychometrics`} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gray-800 text-gray-200 hover:bg-gray-700 border border-gray-700">
              <BarChart3 className="w-3.5 h-3.5" /> Psychometrics
            </Link>
          </>
        }
      />

      <Disclaimer text={detail.data.disclaimer} />
      {p.description && <p className="text-sm text-gray-300">{p.description}</p>}

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Stat label="Instruments" value={s?.instruments ?? instruments.length} />
        <Stat label="Items" value={s?.items ?? '—'} />
        <Stat label="With candidates" value={s?.items_with_candidates ?? '—'} accent="text-indigo-300" />
        <Stat label="Approved" value={s?.approved_items ?? '—'} accent="text-emerald-300" hint={s ? `${s.items_needing_revision} need revision` : undefined} />
        <Stat label="Reviews" value={s?.reviews ?? '—'} accent="text-purple-300" hint={s ? `${s.rejected_candidates} candidates rejected` : undefined} />
      </div>
      {s && s.items > 0 && <ProgressBar value={s.approved_items} max={s.items} />}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <AddInstrument projectId={projectId} onAdded={() => void detail.reload()} />
          {instruments.length === 0 ? (
            <Empty title="No instruments yet">Upload a questionnaire, paste its items, or add the sample GAD-7 to begin.</Empty>
          ) : (
            instruments.map((inst) => (
              <InstrumentCard
                key={inst.id}
                projectId={projectId}
                inst={inst}
                canDelete={canManage}
                onChanged={() => void detail.reload()}
                activeJob={(jobs.jobs ?? []).find((j) => j.instrument_id === inst.id && isActiveJob(j))}
                onJobQueued={() => void jobs.reload()}
              />
            ))
          )}
        </div>
        <div className="space-y-6">
          <JobsPanel state={jobs} instrumentNames={instrumentNames} />
          <Card title="Project status">
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-gray-400">Current</span>
                <StatusBadge status={p.status} />
              </div>
              {canManage && (
                <Field label="Change status">
                  <Select value={p.status} disabled={updateStatus.busy} onChange={(e) => void updateStatus.run(e.target.value)}>
                    {PROJECT_STATUSES.map((st) => (
                      <option key={st} value={st}>{st.replace(/_/g, ' ')}</option>
                    ))}
                  </Select>
                </Field>
              )}
              <ErrorBox error={updateStatus.error || del.error} />
              {canManage && (
                <Button variant="danger" onClick={() => void del.run()} busy={del.busy} className="w-full">
                  <Trash2 className="w-3.5 h-3.5" /> Delete project
                </Button>
              )}
            </div>
          </Card>
          <MembersCard projectId={projectId} ownerId={p.owner_id} canManage={canManage} />
          <ExportsCard projectId={projectId} />
        </div>
      </div>

      <AuditCard projectId={projectId} />
    </div>
  );
}

