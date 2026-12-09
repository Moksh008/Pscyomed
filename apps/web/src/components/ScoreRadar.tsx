import React from 'react';
import { Bar, BarChart, CartesianGrid, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from 'recharts';
import type { Candidate } from '../lib/api';
import { pct } from '../lib/format';

const tooltipStyle = { backgroundColor: '#151C2C', borderColor: '#2A344B', borderRadius: 8, color: '#fff', fontSize: 12 };

/** Reward profile from the candidate's real scores. "Non-drift" = 1 - risk penalty, so all axes read higher = better. */
export function ScoreRadar({ candidate }: { candidate: Candidate }) {
  const judge = candidate.score_details?.judge ?? null;
  const heuristic = candidate.score_details?.heuristic;
  const rows = [
    { metric: 'Semantic', final: candidate.score_semantic, heuristic: heuristic?.semantic, judge: judge?.semantic },
    { metric: 'Cultural', final: candidate.score_cultural, heuristic: heuristic?.cultural, judge: judge?.cultural },
    { metric: 'Linguistic', final: candidate.score_linguistic, heuristic: heuristic?.linguistic, judge: judge?.linguistic },
    { metric: 'Psychometric', final: candidate.score_psychometric, heuristic: heuristic?.psychometric, judge: judge?.psychometric },
    {
      metric: 'Non-drift',
      final: 1 - candidate.penalty_risk,
      heuristic: heuristic?.risk !== undefined ? 1 - heuristic.risk : undefined,
      judge: judge ? 1 - judge.drift_risk : undefined,
    },
  ].map((r) => ({
    metric: r.metric,
    final: Math.round(r.final * 100),
    heuristic: r.heuristic !== undefined ? Math.round(r.heuristic * 100) : undefined,
    judge: r.judge !== undefined ? Math.round(r.judge * 100) : undefined,
  }));

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold text-white">Reward profile</h4>
        <span className="text-xs font-mono font-bold px-2 py-0.5 rounded-md bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
          Total {pct(candidate.total_reward)}
        </span>
      </div>
      <div className="w-full h-56">
        <ResponsiveContainer width="100%" height="100%">
          <RadarChart cx="50%" cy="50%" outerRadius="70%" data={rows}>
            <PolarGrid stroke="#2A344B" />
            <PolarAngleAxis dataKey="metric" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
            <PolarRadiusAxis angle={30} domain={[0, 100]} stroke="#4B5563" tick={{ fontSize: 8 }} />
            <Radar name="Final score" dataKey="final" stroke="#6366F1" fill="#6366F1" fillOpacity={0.4} />
            <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => `${v}%`} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
      <div className="w-full h-48">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
            <CartesianGrid stroke="#1F2937" vertical={false} />
            <XAxis dataKey="metric" tick={{ fontSize: 9, fill: '#9CA3AF' }} />
            <YAxis domain={[0, 100]} tick={{ fontSize: 9, fill: '#9CA3AF' }} />
            <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => `${v}%`} cursor={{ fill: 'rgba(99,102,241,0.08)' }} />
            <Legend wrapperStyle={{ fontSize: 10 }} />
            <Bar dataKey="final" name="Final" fill="#6366F1" radius={[3, 3, 0, 0]} />
            {heuristic && <Bar dataKey="heuristic" name="Heuristic" fill="#10B981" radius={[3, 3, 0, 0]} />}
            {judge && <Bar dataKey="judge" name="LLM critic" fill="#F59E0B" radius={[3, 3, 0, 0]} />}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="text-[10px] text-gray-500">
        Risk penalty: <span className="font-mono text-rose-300">{pct(candidate.penalty_risk)}</span> (shown inverted as “Non-drift”).
        Scores are automated evaluation signals, not clinical truth.
      </p>
    </div>
  );
}
