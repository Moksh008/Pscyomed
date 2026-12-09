import React from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { FlaskConical } from 'lucide-react';
import { api } from '../lib/api';
import { useAsync } from '../lib/hooks';
import { num, pct } from '../lib/format';
import { Card, Empty, ErrorBox, Loading, Notice, PageHeader, Stat, cx } from '../components/ui';

const tooltipStyle = { backgroundColor: '#151C2C', borderColor: '#2A344B', borderRadius: 8, color: '#fff', fontSize: 12 };

function rhoLabel(rho: number) {
  const a = Math.abs(rho);
  const strength = a >= 0.7 ? 'strong' : a >= 0.4 ? 'moderate' : a >= 0.2 ? 'weak' : 'negligible';
  return `${strength} ${rho >= 0 ? 'positive' : 'negative'}`;
}

export default function ExperimentsPage() {
  const s = useAsync(() => api.experiments(), []);

  return (
    <div className="space-y-6 max-w-7xl">
      <PageHeader
        title="AI experiments"
        subtitle="Compare model versions across your projects and check whether the automated reward agrees with expert ratings."
      />
      <ErrorBox error={s.error} onRetry={s.reload} />
      {s.loading && !s.data ? (
        <Loading label="Loading experiment summary…" />
      ) : s.data ? (
        s.data.total_candidates === 0 ? (
          <Empty title="No candidates yet" icon={<FlaskConical className="w-8 h-8" />}>
            Run adaptations in a project to populate model comparisons.
          </Empty>
        ) : (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
              <Stat label="Candidates" value={s.data.total_candidates} />
              <Stat label="Expert reviews" value={s.data.total_reviews} accent="text-purple-300" />
              <Stat label="Model versions" value={s.data.models.length} accent="text-indigo-300" />
            </div>

            <Card title="Model comparison">
              <div className="space-y-5">
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-left text-gray-500 border-b border-gray-800">
                        <th className="py-2 pr-3">Model / origin</th>
                        <th className="py-2 pr-3 text-right">Candidates</th>
                        <th className="py-2 pr-3 text-right">Reviewed</th>
                        <th className="py-2 pr-3 text-right">Semantic</th>
                        <th className="py-2 pr-3 text-right">Cultural</th>
                        <th className="py-2 pr-3 text-right">Linguistic</th>
                        <th className="py-2 pr-3 text-right">Psychometric</th>
                        <th className="py-2 pr-3 text-right">Risk</th>
                        <th className="py-2 pr-3 text-right">AI reward</th>
                        <th className="py-2 pr-3 text-right">Human overall (1–5)</th>
                        <th className="py-2 pr-3 text-right">Acceptance</th>
                        <th className="py-2 text-right">Evidence-grounded</th>
                      </tr>
                    </thead>
                    <tbody>
                      {s.data.models.map((m) => (
                        <tr key={m.model_version} className="border-b border-gray-800/60">
                          <td className="py-2 pr-3 font-mono text-gray-200 break-all">{m.model_version}</td>
                          <td className="py-2 pr-3 text-right font-mono">{m.candidates}</td>
                          <td className="py-2 pr-3 text-right font-mono">{m.reviewed}</td>
                          <td className="py-2 pr-3 text-right font-mono">{num(m.mean_semantic)}</td>
                          <td className="py-2 pr-3 text-right font-mono">{num(m.mean_cultural)}</td>
                          <td className="py-2 pr-3 text-right font-mono">{num(m.mean_linguistic)}</td>
                          <td className="py-2 pr-3 text-right font-mono">{num(m.mean_psychometric)}</td>
                          <td className="py-2 pr-3 text-right font-mono text-rose-300">{num(m.mean_risk)}</td>
                          <td className="py-2 pr-3 text-right font-mono text-indigo-300">{num(m.mean_overall)}</td>
                          <td className="py-2 pr-3 text-right font-mono">{num(m.mean_human_overall)}</td>
                          <td className="py-2 pr-3 text-right font-mono">{pct(m.acceptance_rate)}</td>
                          <td className="py-2 text-right font-mono">{pct(m.evidence_grounding_rate)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="w-full h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={s.data.models} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid stroke="#1F2937" vertical={false} />
                      <XAxis dataKey="model_version" tick={{ fontSize: 9, fill: '#9CA3AF' }} />
                      <YAxis domain={[0, 1]} tick={{ fontSize: 9, fill: '#9CA3AF' }} />
                      <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(99,102,241,0.08)' }} />
                      <Legend wrapperStyle={{ fontSize: 10 }} />
                      <Bar dataKey="mean_semantic" name="Semantic" fill="#10B981" />
                      <Bar dataKey="mean_cultural" name="Cultural" fill="#6366F1" />
                      <Bar dataKey="mean_linguistic" name="Linguistic" fill="#A855F7" />
                      <Bar dataKey="mean_psychometric" name="Psychometric" fill="#F59E0B" />
                      <Bar dataKey="mean_risk" name="Risk" fill="#F43F5E" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </Card>

            <Card title="Reward-model calibration (Spearman ρ, AI score vs expert rating)">
              <div className="space-y-3">
                <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                  {Object.entries(s.data.calibration).map(([dim, r]) => (
                    <div key={dim} className="p-4 rounded-xl bg-gray-900/60 border border-gray-800">
                      <p className="text-[11px] font-bold tracking-wider text-gray-500 uppercase">{dim}</p>
                      {r ? (
                        <>
                          <p className={cx('text-2xl font-bold font-mono mt-1', r.rho >= 0.4 ? 'text-emerald-300' : r.rho >= 0 ? 'text-amber-300' : 'text-rose-300')}>
                            {num(r.rho, 3)}
                          </p>
                          <p className="text-[11px] text-gray-500">p = {num(r.p_value, 4)} · n = {r.n}</p>
                          <p className="text-[11px] text-gray-400">{rhoLabel(r.rho)}</p>
                        </>
                      ) : (
                        <p className="text-xs text-gray-500 mt-2">Not enough varied reviews (need ≥ 3 with variation).</p>
                      )}
                    </div>
                  ))}
                </div>
                <Notice>
                  Calibration measures whether the automated reward ranks candidates the way experts do. Low or unstable ρ means AI scores should not be
                  used to pre-filter candidates for this population. Small n gives unreliable estimates.
                </Notice>
              </div>
            </Card>
          </>
        )
      ) : null}
    </div>
  );
}
