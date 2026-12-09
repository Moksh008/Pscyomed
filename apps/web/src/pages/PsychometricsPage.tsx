import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { BarChart3, Beaker, FileUp, Network, Play, Trash2 } from 'lucide-react';
import { api, type AnalysisResults, type Dataset, type EfaOutcome, type EfaResult, type Rotation, type Validity } from '../lib/api';
import { rememberProject, useAction, useAsync } from '../lib/hooks';
import { dateTime, num, pct } from '../lib/format';
import { Button, Card, Disclaimer, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Select, Stat, cx } from '../components/ui';

const tooltipStyle = { backgroundColor: '#151C2C', borderColor: '#2A344B', borderRadius: 8, color: '#fff', fontSize: 12 };
const PALETTE = ['#6366F1', '#10B981', '#F59E0B', '#EC4899', '#06B6D4', '#A855F7', '#84CC16', '#F43F5E'];

const isSynthetic = (d: { name: string }) => d.name.startsWith('SYNTHETIC');

function DatasetsCard({ projectId, datasets, onChanged, onAnalyzed }: {
  projectId: number;
  datasets: Dataset[];
  onChanged: () => Promise<void>;
  onAnalyzed: () => Promise<void>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const [datasetId, setDatasetId] = useState<number | ''>('');
  const [scaleMin, setScaleMin] = useState('');
  const [scaleMax, setScaleMax] = useState('');
  const [nFactors, setNFactors] = useState('');
  const [rotation, setRotation] = useState<Rotation>('promax');
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (datasetId === '' || !datasets.some((d) => d.id === datasetId)) setDatasetId(datasets[datasets.length - 1]?.id ?? '');
  }, [datasets, datasetId]);

  const upload = useAction(async () => {
    if (!file) throw new Error('Choose a CSV file.');
    const ds = await api.uploadDataset(projectId, file, name.trim() || undefined);
    setFile(null);
    setName('');
    if (fileRef.current) fileRef.current.value = '';
    await onChanged();
    setDatasetId(ds.id);
  });
  const synthetic = useAction(async () => {
    const ds = await api.syntheticDataset(projectId);
    await onChanged();
    setDatasetId(ds.id);
  });
  const analyze = useAction(async () => {
    if (datasetId === '') throw new Error('Select a dataset.');
    const lo = scaleMin.trim() === '' ? null : Number(scaleMin);
    const hi = scaleMax.trim() === '' ? null : Number(scaleMax);
    if ((lo !== null && Number.isNaN(lo)) || (hi !== null && Number.isNaN(hi))) throw new Error('Scale bounds must be numbers.');
    if (lo !== null && hi !== null && hi <= lo) throw new Error('Scale maximum must be greater than the minimum.');
    const k = nFactors.trim() === '' ? null : Number(nFactors);
    if (k !== null && (!Number.isInteger(k) || k < 1 || k > 20)) throw new Error('Number of factors must be a whole number from 1 to 20 (or empty for parallel analysis).');
    await api.analyze(datasetId, lo, hi, { n_factors: k, rotation });
    await onAnalyzed();
  });
  const remove = useAction(async (d: Dataset) => {
    if (!window.confirm(`Permanently delete dataset "${d.name}" and its reports?`)) return;
    await api.deleteDataset(d.id);
    await onChanged();
  });

  return (
    <Card title="Pilot data" icon={<FileUp className="w-4 h-4 text-indigo-400" />}>
      <div className="space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="space-y-3">
            <p className="text-xs font-semibold text-gray-200">Upload responses (CSV)</p>
            <p className="text-[11px] text-gray-500">One row per respondent, one numeric column per item. Non-numeric columns (IDs, demographics) are dropped automatically.</p>
            <input
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs text-gray-300 file:mr-3 file:px-3 file:py-2 file:rounded-lg file:border-0 file:bg-indigo-600 file:text-white file:font-semibold hover:file:bg-indigo-500"
            />
            <Input placeholder="Dataset name (optional)" maxLength={255} value={name} onChange={(e) => setName(e.target.value)} />
            <Button variant="primary" onClick={() => void upload.run()} busy={upload.busy} disabled={!file}>
              <FileUp className="w-3.5 h-3.5" /> Upload CSV
            </Button>
            <ErrorBox error={upload.error} />
          </div>
          <div className="space-y-3 p-4 rounded-xl border border-dashed border-amber-500/40 bg-amber-500/5">
            <p className="text-xs font-semibold text-amber-200 flex items-center gap-1.5"><Beaker className="w-3.5 h-3.5" /> Synthetic demo data</p>
            <p className="text-[11px] text-amber-100/80">
              Generates simulated responses (150 respondents, 0–3 scale) to demonstrate the analysis. <strong>These are not real participants</strong> and
              must never be reported as pilot results.
            </p>
            <Button onClick={() => void synthetic.run()} busy={synthetic.busy}>
              <Beaker className="w-3.5 h-3.5" /> Generate SYNTHETIC dataset
            </Button>
            <ErrorBox error={synthetic.error} />
          </div>
        </div>

        {datasets.length === 0 ? (
          <Empty title="No datasets yet">Upload pilot responses or generate a synthetic demo dataset.</Empty>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-gray-500 border-b border-gray-800">
                    <th className="py-2 pr-3">Dataset</th>
                    <th className="py-2 pr-3 text-right">Respondents</th>
                    <th className="py-2 pr-3 text-right">Items</th>
                    <th className="py-2 pr-3">Dropped columns</th>
                    <th className="py-2 pr-3">Uploaded</th>
                    <th className="py-2" />
                  </tr>
                </thead>
                <tbody>
                  {datasets.map((d) => (
                    <tr key={d.id} className="border-b border-gray-800/60">
                      <td className="py-2 pr-3 text-gray-200">
                        {d.name}
                        {isSynthetic(d) && <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">SYNTHETIC</span>}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono">{d.n_respondents}</td>
                      <td className="py-2 pr-3 text-right font-mono">{d.columns.length}</td>
                      <td className="py-2 pr-3 text-gray-500">{d.dropped_columns.length ? d.dropped_columns.join(', ') : '—'}</td>
                      <td className="py-2 pr-3 text-gray-500 whitespace-nowrap">{dateTime(d.created_at)}</td>
                      <td className="py-2 text-right">
                        <Button variant="ghost" onClick={() => void remove.run(d)} disabled={remove.busy} aria-label={`Delete ${d.name}`}>
                          <Trash2 className="w-3.5 h-3.5" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <ErrorBox error={remove.error} />
            <div className="grid grid-cols-1 md:grid-cols-[minmax(0,2fr)_1fr_1fr_1fr_1fr_auto] gap-3 items-end">
              <Field label="Dataset to analyse">
                <Select value={datasetId} onChange={(e) => setDatasetId(Number(e.target.value))}>
                  {datasets.map((d) => <option key={d.id} value={d.id}>{d.name} (n={d.n_respondents})</option>)}
                </Select>
              </Field>
              <Field label="Scale min" hint="Optional; inferred if empty">
                <Input inputMode="decimal" value={scaleMin} onChange={(e) => setScaleMin(e.target.value)} placeholder="e.g. 0" />
              </Field>
              <Field label="Scale max" hint="Optional">
                <Input inputMode="decimal" value={scaleMax} onChange={(e) => setScaleMax(e.target.value)} placeholder="e.g. 3" />
              </Field>
              <Field label="EFA factors" hint="Empty = parallel analysis">
                <Input type="number" min={1} max={20} step={1} value={nFactors} onChange={(e) => setNFactors(e.target.value)} placeholder="auto" />
              </Field>
              <Field label="Rotation" hint="Oblique / orthogonal">
                <Select value={rotation} onChange={(e) => setRotation(e.target.value as Rotation)}>
                  <option value="promax">Promax</option>
                  <option value="varimax">Varimax</option>
                  <option value="none">None</option>
                </Select>
              </Field>
              <Button variant="primary" onClick={() => void analyze.run()} busy={analyze.busy} className="mb-5">
                <Play className="w-3.5 h-3.5" /> Run analysis
              </Button>
            </div>
            <ErrorBox error={analyze.error} />
          </>
        )}
      </div>
    </Card>
  );
}

function ReliabilitySection({ results }: { results: AnalysisResults }) {
  const rel = results.reliability;
  const [lo, hi] = rel.alpha_ci95 ?? [null, null];
  const ts = results.total_score ?? {};
  return (
    <Card title="Reliability" icon={<BarChart3 className="w-4 h-4 text-indigo-400" />}>
      <div className="space-y-4">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="Cronbach's α" value={num(rel.cronbach_alpha)} accent="text-indigo-300" hint={`95% CI [${num(lo)}, ${num(hi)}]`} />
          <Stat label="McDonald's ω" value={num(rel.mcdonald_omega)} accent="text-purple-300" />
          <Stat label="Sample size" value={rel.sample_size} hint={rel.excluded_incomplete_rows ? `${rel.excluded_incomplete_rows} incomplete rows excluded` : 'complete cases'} />
          <Stat label="Items" value={rel.items_count} />
        </div>
        <Notice>{rel.interpretation}</Notice>
        <div className="grid grid-cols-3 md:grid-cols-6 gap-2 text-xs">
          {(['mean', 'sd', 'min', 'max', 'skewness', 'kurtosis'] as const).map((k) => (
            <div key={k} className="p-2.5 rounded-lg bg-gray-900/60 border border-gray-800">
              <p className="text-gray-500">Total {k}</p>
              <p className="font-mono text-gray-200">{num(ts[k] ?? null)}</p>
            </div>
          ))}
        </div>
        {results.notes?.map((n, i) => (
          <p key={i} className="text-[11px] text-gray-500">{n}</p>
        ))}
      </div>
    </Card>
  );
}

function ItemsSection({ results }: { results: AnalysisResults }) {
  const items = results.items;
  const alpha = results.reliability.cronbach_alpha;
  const { data, keys } = useMemo(() => {
    const keySet = new Set<string>();
    items.forEach((it) => Object.keys(it.distribution ?? {}).forEach((k) => keySet.add(k)));
    const keys = [...keySet].sort((a, b) => Number(a) - Number(b));
    return {
      keys,
      data: items.map((it) => ({ item: it.item, ...Object.fromEntries(keys.map((k) => [k, it.distribution?.[k] ?? 0])) })),
    };
  }, [items]);

  return (
    <Card title="Item analysis">
      <div className="space-y-5">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-gray-500 border-b border-gray-800">
                <th className="py-2 pr-3">Item</th>
                <th className="py-2 pr-3 text-right">n</th>
                <th className="py-2 pr-3 text-right">Mean</th>
                <th className="py-2 pr-3 text-right">SD</th>
                <th className="py-2 pr-3 text-right">Difficulty</th>
                <th className="py-2 pr-3 text-right" title="Corrected item-total correlation">Corrected r<sub>it</sub></th>
                <th className="py-2 pr-3 text-right">α if deleted</th>
                <th className="py-2 pr-3 text-right">Loading</th>
                <th className="py-2 pr-3 text-right">Floor %</th>
                <th className="py-2 pr-3 text-right">Ceiling %</th>
                <th className="py-2">Flag</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => {
                const raisesAlpha = alpha != null && it.alpha_if_deleted != null && it.alpha_if_deleted > alpha;
                return (
                  <tr key={it.item} className="border-b border-gray-800/60">
                    <td className="py-1.5 pr-3 font-mono text-gray-200">{it.item}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{it.n}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(it.mean)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(it.sd)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(it.difficulty)}</td>
                    <td className={cx('py-1.5 pr-3 text-right font-mono', it.corrected_item_total_r != null && it.corrected_item_total_r < 0.3 ? 'text-rose-300' : 'text-emerald-300')}>
                      {num(it.corrected_item_total_r)}
                    </td>
                    <td className={cx('py-1.5 pr-3 text-right font-mono', raisesAlpha && 'text-amber-300')} title={raisesAlpha ? 'Deleting this item would raise α' : undefined}>
                      {num(it.alpha_if_deleted)}
                    </td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(it.factor_loading)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(it.floor_pct, 1)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(it.ceiling_pct, 1)}</td>
                    <td className="py-1.5 text-amber-300">{it.flag ?? ''}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div>
          <p className="text-xs font-semibold text-gray-300 mb-2">Response distribution per item</p>
          <div className="w-full h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data} margin={{ top: 4, right: 8, left: -10, bottom: 0 }}>
                <CartesianGrid stroke="#1F2937" vertical={false} />
                <XAxis dataKey="item" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} allowDecimals={false} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(99,102,241,0.08)' }} />
                <Legend wrapperStyle={{ fontSize: 10 }} formatter={(v) => `Response ${v}`} />
                {keys.map((k, i) => (
                  <Bar key={k} dataKey={k} stackId="d" fill={PALETTE[i % PALETTE.length]} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </Card>
  );
}

const fmtP = (p: number | null | undefined): string => {
  if (p === null || p === undefined || Number.isNaN(p)) return '—';
  if (p < 0.001) return 'p < .001';
  return `p = ${p.toFixed(3).replace(/^0/, '')}`;
};

const isEfaError = (e: EfaOutcome): e is { error: string } => 'error' in e && typeof (e as { error?: unknown }).error === 'string';

function EfaSection({ efa }: { efa: EfaOutcome | undefined }) {
  if (!efa) {
    return (
      <Card title="Exploratory factor analysis" icon={<Network className="w-4 h-4 text-indigo-400" />}>
        <Notice>This report was created before EFA was available. Run the analysis again to include it.</Notice>
      </Card>
    );
  }
  if (isEfaError(efa)) {
    return (
      <Card title="Exploratory factor analysis" icon={<Network className="w-4 h-4 text-indigo-400" />}>
        <Notice>EFA not computed: {efa.error}</Notice>
      </Card>
    );
  }
  return <EfaResults efa={efa} />;
}

function EfaResults({ efa }: { efa: EfaResult }) {
  const pa = efa.parallel_analysis;
  const k = efa.n_factors;
  const factors = Array.from({ length: k }, (_, i) => `F${i + 1}`);
  const scree = useMemo(
    () =>
      pa.observed_eigenvalues.map((v, i) => ({
        factor: i + 1,
        observed: v,
        random: pa.random_eigenvalues[i] ?? null,
      })),
    [pa],
  );
  const kmoTone = efa.kmo.overall == null ? 'text-gray-300' : efa.kmo.overall >= 0.7 ? 'text-emerald-300' : efa.kmo.overall >= 0.6 ? 'text-amber-300' : 'text-rose-300';
  const b = efa.bartlett;
  return (
    <Card title="Exploratory factor analysis" icon={<Network className="w-4 h-4 text-indigo-400" />}>
      <div className="space-y-5">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="KMO (overall)" value={num(efa.kmo.overall)} accent={kmoTone} hint={efa.kmo.interpretation} />
          <Stat
            label="Bartlett's test"
            value={b.chi_square == null ? '—' : <span className="text-lg">χ²({b.df ?? '—'}) = {num(b.chi_square, 1)}</span>}
            accent="text-indigo-300"
            hint={b.note ?? fmtP(b.p_value)}
          />
          <Stat
            label="Factors retained"
            value={k}
            accent="text-purple-300"
            hint={`Parallel analysis suggests ${pa.suggested_factors} · Kaiser (eigenvalue > 1) ${pa.kaiser_factors}`}
          />
          <Stat label="Variance explained" value={pct(efa.total_variance_explained, 1)} accent="text-emerald-300" hint={`${efa.extraction} · ${efa.rotation} rotation`} />
        </div>
        <p className="text-[11px] text-gray-500">
          n = {efa.n} complete responses · {efa.items_count} items.
          {k !== pa.suggested_factors && ` The number of factors was set manually (${k}); parallel analysis suggests ${pa.suggested_factors}.`}
        </p>
        {efa.notes?.map((n) => (
          <p key={n} className="text-[11px] text-amber-300">{n}</p>
        ))}

        <div>
          <p className="text-xs font-semibold text-gray-300 mb-2">Scree plot — observed vs parallel-analysis eigenvalues</p>
          <div className="w-full h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={scree} margin={{ top: 4, right: 12, left: -10, bottom: 0 }}>
                <CartesianGrid stroke="#1F2937" vertical={false} />
                <XAxis dataKey="factor" tick={{ fontSize: 10, fill: '#9CA3AF' }} label={{ value: 'Factor', position: 'insideBottomRight', offset: -2, fontSize: 10, fill: '#6B7280' }} />
                <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => (typeof v === 'number' ? v.toFixed(3) : v)} labelFormatter={(l) => `Factor ${l}`} />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <Line type="monotone" dataKey="observed" name="Observed eigenvalue" stroke="#6366F1" strokeWidth={2} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="random" name="Parallel analysis (random)" stroke="#F59E0B" strokeWidth={2} strokeDasharray="5 4" dot={{ r: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="text-[11px] text-gray-500">Factors whose observed eigenvalue exceeds the random-data eigenvalue are retained by parallel analysis.</p>
        </div>

        <div className="overflow-x-auto">
          <p className="text-xs font-semibold text-gray-300 mb-2">
            {efa.rotation === 'promax' ? 'Pattern loadings' : 'Factor loadings'} <span className="font-normal text-gray-500">(|loading| ≥ 0.40 highlighted, primary factor in bold)</span>
          </p>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-gray-500 border-b border-gray-800">
                <th className="py-2 pr-3">Item</th>
                {factors.map((f) => <th key={f} className="py-2 pr-3 text-right">{f}</th>)}
                <th className="py-2 pr-3 text-right">h²</th>
                <th className="py-2 pr-3 text-right" title="Kaiser-Meyer-Olkin measure per item">KMO</th>
                <th className="py-2">Flag</th>
              </tr>
            </thead>
            <tbody>
              {efa.items.map((it) => (
                <tr key={it.item} className="border-b border-gray-800/60">
                  <td className="py-1.5 pr-3 font-mono text-gray-200">{it.item}</td>
                  {factors.map((f, i) => {
                    const v = it.loadings[i] ?? null;
                    const strong = v != null && Math.abs(v) >= 0.4;
                    const primary = it.primary_factor === i + 1;
                    return (
                      <td
                        key={f}
                        className={cx(
                          'py-1.5 pr-3 text-right font-mono',
                          strong ? 'text-emerald-300 bg-emerald-500/10' : 'text-gray-500',
                          primary && 'font-bold',
                          primary && !strong && 'text-gray-200',
                        )}
                      >
                        {num(v)}
                      </td>
                    );
                  })}
                  <td className="py-1.5 pr-3 text-right font-mono text-gray-300">{num(it.communality)}</td>
                  <td className="py-1.5 pr-3 text-right font-mono text-gray-400">{num(efa.kmo.per_item?.[it.item] ?? null)}</td>
                  <td className="py-1.5 text-amber-300">{it.flag ?? ''}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="text-gray-400">
                <td className="py-2 pr-3 font-semibold">Variance</td>
                {factors.map((f, i) => <td key={f} className="py-2 pr-3 text-right font-mono">{pct(efa.variance_explained[i] ?? null, 1)}</td>)}
                <td className="py-2 pr-3 text-right font-mono text-gray-200" title="Total variance explained">{pct(efa.total_variance_explained, 1)}</td>
                <td colSpan={2} />
              </tr>
            </tfoot>
          </table>
          {efa.rotation === 'promax' && (
            <p className="mt-1 text-[11px] text-gray-500">With an oblique rotation, variance per factor is computed from pattern × structure loadings and factors overlap.</p>
          )}
        </div>

        {efa.factor_correlations && (
          <div className="overflow-x-auto">
            <p className="text-xs font-semibold text-gray-300 mb-2">Factor correlations</p>
            <table className="text-xs">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800">
                  <th className="py-1.5 pr-4" />
                  {factors.map((f) => <th key={f} className="py-1.5 pr-4 text-right">{f}</th>)}
                </tr>
              </thead>
              <tbody>
                {efa.factor_correlations.map((row, i) => (
                  <tr key={i} className="border-b border-gray-800/60">
                    <td className="py-1.5 pr-4 text-gray-400 font-semibold">{factors[i] ?? `F${i + 1}`}</td>
                    {row.map((v, j) => (
                      <td key={j} className={cx('py-1.5 pr-4 text-right font-mono', i === j ? 'text-gray-600' : v != null && Math.abs(v) >= 0.3 ? 'text-amber-300' : 'text-gray-300')}>
                        {num(v)}
                      </td>
                    ))}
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

function ValiditySection({ validity }: { validity: Validity }) {
  const cvi = validity.content_validity;
  const agr = validity.decision_agreement;
  const overall = validity.overall_rating_agreement;
  return (
    <Card title="Expert content validity & agreement">
      <div className="space-y-4">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="S-CVI/Ave" value={num(cvi.s_cvi_ave)} accent="text-emerald-300" />
          <Stat label="S-CVI/UA" value={num(cvi.s_cvi_ua)} accent="text-emerald-300" />
          <Stat
            label="Decision agreement κ"
            value={num(agr.kappa)}
            accent="text-indigo-300"
            hint={agr.method ? `${agr.method === 'cohen' ? "Cohen's" : "Fleiss'"} κ · ${agr.subjects} candidates` : 'needs ≥2 raters per candidate'}
          />
          {overall && (
            <Stat label="Overall-rating κ" value={num(overall.kappa)} accent="text-purple-300" hint={overall.interpretation} />
          )}
        </div>
        <Notice>
          {cvi.interpretation}. Decision agreement: {agr.interpretation}.
        </Notice>
        <p className="text-[11px] text-gray-500">
          I-CVI uses each reviewer's latest construct-preservation rating on the approved (or latest reviewed) version; ratings ≥ {cvi.relevant_threshold ?? 4} count as relevant.
        </p>
        {cvi.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-gray-500 border-b border-gray-800">
                  <th className="py-2 pr-3">Item</th>
                  <th className="py-2 pr-3 text-right">Experts</th>
                  <th className="py-2 pr-3 text-right">Relevant</th>
                  <th className="py-2 pr-3 text-right">I-CVI</th>
                  <th className="py-2">Acceptable</th>
                </tr>
              </thead>
              <tbody>
                {cvi.items.map((i) => (
                  <tr key={i.item} className="border-b border-gray-800/60">
                    <td className="py-1.5 pr-3 text-gray-200">{i.item}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{i.experts}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{i.relevant}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{num(i.i_cvi)}</td>
                    <td className={cx('py-1.5', i.acceptable ? 'text-emerald-300' : 'text-rose-300')}>{i.acceptable ? 'Yes' : 'No'}</td>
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

export default function PsychometricsPage() {
  const { id = '' } = useParams();
  const projectId = Number(id);
  const valid = Number.isFinite(projectId);
  const project = useAsync(() => api.getProject(projectId), [projectId], valid);
  const psy = useAsync(() => api.projectPsychometrics(projectId), [projectId], valid);

  useEffect(() => {
    const p = project.data?.project;
    if (p) rememberProject(p.id, p.name);
  }, [project.data]);

  if (!valid) return <ErrorBox error="Invalid project id." />;
  const p = project.data?.project;
  const report = psy.data?.latest_report ?? null;
  const results = report?.results;
  const ds = report ? psy.data?.datasets.find((d) => d.id === report.dataset_id) : undefined;
  const synthetic = results?.dataset?.synthetic ?? (ds ? isSynthetic(ds) : false);

  return (
    <div className="space-y-6 max-w-7xl">
      <PageHeader
        title="Psychometric analysis"
        subtitle={p ? <span><Link to={`/projects/${p.id}`} className="text-indigo-400 hover:underline">{p.name}</Link> · pilot reliability, item analysis and expert content validity</span> : 'Pilot reliability, item analysis and expert content validity'}
      />
      <Disclaimer text={project.data?.disclaimer} />
      <ErrorBox error={project.error} onRetry={project.reload} />
      <ErrorBox error={psy.error} onRetry={psy.reload} />

      {psy.loading && !psy.data ? (
        <Loading label="Loading psychometrics…" />
      ) : psy.data ? (
        <>
          <DatasetsCard projectId={projectId} datasets={psy.data.datasets} onChanged={psy.reload} onAnalyzed={psy.reload} />

          {results ? (
            <>
              <div className="flex items-center justify-between flex-wrap gap-2 text-xs text-gray-400">
                <span>
                  Latest report #{report!.id} on <strong className="text-gray-200">{results.dataset?.name ?? ds?.name ?? `dataset #${report!.dataset_id}`}</strong> · {dateTime(report!.created_at)}
                </span>
              </div>
              {synthetic && (
                <Notice tone="warning">
                  <strong>SYNTHETIC DATA.</strong> These statistics were computed on simulated responses for demonstration only — they say nothing about the
                  real performance of this adaptation.
                </Notice>
              )}
              <ReliabilitySection results={results} />
              <ItemsSection results={results} />
              <EfaSection efa={results.efa} />
            </>
          ) : (
            psy.data.datasets.length > 0 && <Empty title="No analysis yet">Select a dataset above and run the analysis.</Empty>
          )}

          <ValiditySection validity={psy.data.validity} />
        </>
      ) : null}
    </div>
  );
}
