import React, { useState } from 'react';
import { CheckCircle2, PenLine, Save, Send } from 'lucide-react';
import { api, REVIEW_FLAGS, type Candidate, type Decision, type ReviewCreate, type ReviewFlag } from '../lib/api';
import { useAction, useAsync } from '../lib/hooks';
import { dateTime, humanize, pct } from '../lib/format';
import { Button, ErrorBox, Field, Loading, OriginBadge, StatusBadge, TextArea, cx } from './ui';

// ------------------------------------------------------------------ manual expert translation
export function ManualCandidateForm({ itemId, onCreated, onCancel, intro }: {
  itemId: number;
  onCreated: (c: Candidate) => void;
  onCancel?: () => void;
  intro?: React.ReactNode;
}) {
  const [text, setText] = useState('');
  const [back, setBack] = useState('');
  const [rationale, setRationale] = useState('');
  const save = useAction(async () => {
    const c = await api.addManualCandidate(itemId, {
      adapted_text: text.trim(),
      back_translation: back.trim(),
      cultural_rationale: rationale.trim(),
    });
    setText('');
    setBack('');
    setRationale('');
    onCreated(c);
  });
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        void save.run();
      }}
    >
      {intro}
      <Field label="Expert translation" required>
        <TextArea rows={2} required maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
      </Field>
      <Field label="Back-translation" hint="Recommended: used to check semantic equivalence (an independent machine back-translation is preferred when a translator is configured).">
        <TextArea rows={2} maxLength={2000} value={back} onChange={(e) => setBack(e.target.value)} />
      </Field>
      <Field label="Cultural rationale">
        <TextArea rows={2} maxLength={5000} value={rationale} onChange={(e) => setRationale(e.target.value)} />
      </Field>
      <ErrorBox error={save.error} />
      <div className="flex justify-end gap-2">
        {onCancel && <Button onClick={onCancel}>Cancel</Button>}
        <Button type="submit" variant="primary" busy={save.busy} disabled={!text.trim()}>
          <Save className="w-3.5 h-3.5" /> Save expert translation
        </Button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------ expert edit (new version)
export function EditCandidateForm({ candidate, onSaved, onCancel }: { candidate: Candidate; onSaved: (c: Candidate) => void; onCancel: () => void }) {
  const [text, setText] = useState(candidate.adapted_text);
  const [back, setBack] = useState(candidate.back_translation);
  const [rationale, setRationale] = useState(candidate.cultural_rationale);
  const save = useAction(async () => {
    const c = await api.editCandidate(candidate.id, {
      adapted_text: text.trim(),
      back_translation: back.trim(),
      cultural_rationale: rationale.trim(),
    });
    onSaved(c);
  });
  const unchanged = text.trim() === candidate.adapted_text && back.trim() === candidate.back_translation && rationale.trim() === candidate.cultural_rationale;
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        void save.run();
      }}
    >
      <p className="text-xs text-gray-400">
        Saving creates <strong className="text-gray-200">a new expert version</strong> derived from v{candidate.version}. The original is never overwritten,
        and the new version is re-scored by the reward engine.
      </p>
      <Field label="Adapted text" required>
        <TextArea rows={2} required maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
      </Field>
      <Field label="Back-translation">
        <TextArea rows={2} maxLength={2000} value={back} onChange={(e) => setBack(e.target.value)} />
      </Field>
      <Field label="Cultural rationale">
        <TextArea rows={3} maxLength={5000} value={rationale} onChange={(e) => setRationale(e.target.value)} />
      </Field>
      <ErrorBox error={save.error} />
      <div className="flex justify-end gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <Button type="submit" variant="primary" busy={save.busy} disabled={!text.trim() || unchanged}>
          <PenLine className="w-3.5 h-3.5" /> Save as new version
        </Button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------ review
const RATINGS: { key: keyof Pick<ReviewCreate, 'semantic_rating' | 'cultural_rating' | 'linguistic_rating' | 'psychometric_rating' | 'overall_rating'>; label: string; hint: string }[] = [
  { key: 'semantic_rating', label: 'Semantic equivalence', hint: 'Same meaning as the original' },
  { key: 'cultural_rating', label: 'Cultural appropriateness', hint: 'Natural and relevant for the population' },
  { key: 'linguistic_rating', label: 'Linguistic quality', hint: 'Grammar, register, readability' },
  { key: 'psychometric_rating', label: 'Construct preservation', hint: 'Used for content validity (CVI)' },
  { key: 'overall_rating', label: 'Overall', hint: 'Used for preference pairs' },
];

function RatingInput({ value, onChange, label }: { value: number; onChange: (v: number) => void; label: string }) {
  return (
    <div className="flex gap-1" role="radiogroup" aria-label={label}>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          onClick={() => onChange(n)}
          className={cx(
            'w-8 h-8 rounded-lg text-xs font-bold border transition-all',
            value === n ? 'bg-indigo-600 border-indigo-400 text-white' : 'bg-gray-900 border-gray-700 text-gray-400 hover:border-indigo-500',
          )}
        >
          {n}
        </button>
      ))}
    </div>
  );
}

export function ReviewForm({ candidate, onSubmitted }: { candidate: Candidate; onSubmitted: (c: Candidate) => void }) {
  const [ratings, setRatings] = useState({ semantic_rating: 0, cultural_rating: 0, linguistic_rating: 0, psychometric_rating: 0, overall_rating: 0 });
  const [decision, setDecision] = useState<Decision | null>(null);
  const [flags, setFlags] = useState<ReviewFlag[]>([]);
  const [comments, setComments] = useState('');
  const submit = useAction(async () => {
    if (Object.values(ratings).some((v) => v < 1)) throw new Error('Please rate all five dimensions (1–5).');
    if (!decision) throw new Error('Choose a decision.');
    const c = await api.review(candidate.id, { ...ratings, decision, flags, comments: comments.trim() || null });
    setRatings({ semantic_rating: 0, cultural_rating: 0, linguistic_rating: 0, psychometric_rating: 0, overall_rating: 0 });
    setDecision(null);
    setFlags([]);
    setComments('');
    onSubmitted(c);
  });
  const toggleFlag = (f: ReviewFlag) => setFlags((fs) => (fs.includes(f) ? fs.filter((x) => x !== f) : [...fs, f]));

  const decisionBtn = (d: Decision, label: string, cls: string) => (
    <button
      type="button"
      onClick={() => setDecision(d)}
      aria-pressed={decision === d}
      className={cx('flex-1 px-3 py-2 rounded-xl text-xs font-bold border transition-all', decision === d ? cls : 'bg-gray-900 border-gray-700 text-gray-400 hover:text-white')}
    >
      {label}
    </button>
  );

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        void submit.run();
      }}
    >
      <div className="space-y-2.5">
        {RATINGS.map((r) => (
          <div key={r.key} className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <p className="text-xs font-semibold text-gray-200">{r.label}</p>
              <p className="text-[10px] text-gray-500">{r.hint}</p>
            </div>
            <RatingInput label={r.label} value={ratings[r.key]} onChange={(v) => setRatings((s) => ({ ...s, [r.key]: v }))} />
          </div>
        ))}
        <p className="text-[10px] text-gray-500">1 = very poor · 3 = acceptable · 5 = excellent</p>
      </div>
      <div>
        <p className="text-xs font-semibold text-gray-200 mb-1.5">Flags</p>
        <div className="flex flex-wrap gap-2">
          {REVIEW_FLAGS.map((f) => (
            <label key={f} className={cx('flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] cursor-pointer', flags.includes(f) ? 'bg-amber-500/15 border-amber-500/40 text-amber-200' : 'bg-gray-900 border-gray-700 text-gray-400')}>
              <input type="checkbox" className="accent-amber-500" checked={flags.includes(f)} onChange={() => toggleFlag(f)} />
              {humanize(f)}
            </label>
          ))}
        </div>
      </div>
      <Field label="Comments" hint="Strongly recommended for Revise / Reject — fed back to the AI agents when regenerating.">
        <TextArea rows={3} maxLength={5000} value={comments} onChange={(e) => setComments(e.target.value)} />
      </Field>
      <div className="flex gap-2">
        {decisionBtn('ACCEPT', 'Accept', 'bg-emerald-600/30 border-emerald-500 text-emerald-200')}
        {decisionBtn('REVISE', 'Request revision', 'bg-amber-600/30 border-amber-500 text-amber-200')}
        {decisionBtn('REJECT', 'Reject', 'bg-rose-600/30 border-rose-500 text-rose-200')}
      </div>
      {decision === 'ACCEPT' && (
        <p className="text-[11px] text-gray-400">Accepting approves this version; any previously approved version of this item becomes superseded.</p>
      )}
      <ErrorBox error={submit.error} />
      <div className="flex justify-end">
        <Button type="submit" variant="primary" busy={submit.busy}>
          <Send className="w-3.5 h-3.5" /> Submit review
        </Button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------ reviews + history
export function ReviewList({ candidate }: { candidate: Candidate }) {
  if (candidate.reviews.length === 0) return <p className="text-xs text-gray-500">No expert reviews yet.</p>;
  return (
    <ul className="space-y-2">
      {candidate.reviews.map((r) => (
        <li key={r.id} className="p-3 rounded-xl bg-gray-900/60 border border-gray-800 text-xs space-y-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="font-semibold text-white">{r.reviewer_name ?? `Reviewer #${r.reviewer_id}`}</span>
            <div className="flex items-center gap-2">
              <StatusBadge status={r.decision} />
              <span className="text-gray-500">{dateTime(r.created_at)}</span>
            </div>
          </div>
          <p className="text-gray-400 font-mono text-[11px]">
            sem {r.semantic_rating} · cult {r.cultural_rating} · ling {r.linguistic_rating} · psy {r.psychometric_rating} · overall {r.overall_rating}
          </p>
          {r.flags.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {r.flags.map((f) => (
                <span key={f} className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 text-[10px]">{humanize(f)}</span>
              ))}
            </div>
          )}
          {r.comments && <p className="text-gray-300 whitespace-pre-wrap">{r.comments}</p>}
        </li>
      ))}
    </ul>
  );
}

export function VersionHistory({ candidateId, onSelect }: { candidateId: number; onSelect?: (id: number) => void }) {
  const history = useAsync(() => api.history(candidateId), [candidateId]);
  if (history.loading && !history.data) return <Loading label="Loading history…" />;
  if (history.error) return <ErrorBox error={history.error} onRetry={history.reload} />;
  const chain = history.data ?? [];
  return (
    <ol className="relative border-l border-gray-700 ml-2 space-y-3">
      {chain.map((c, i) => (
        <li key={c.id} className="ml-4">
          <span className={cx('absolute -left-1.5 w-3 h-3 rounded-full border', i === chain.length - 1 ? 'bg-indigo-500 border-indigo-300' : 'bg-gray-700 border-gray-500')} />
          <div className="flex items-center gap-2 flex-wrap text-xs">
            <button onClick={() => onSelect?.(c.id)} className="font-semibold text-indigo-300 hover:underline">
              v{c.version}
            </button>
            <OriginBadge origin={c.origin} />
            <StatusBadge status={c.status} />
            <span className="text-gray-500 font-mono">reward {pct(c.total_reward)}</span>
            <span className="text-gray-600">{dateTime(c.created_at)}</span>
          </div>
          <p className="text-sm text-gray-200 mt-1">{c.adapted_text}</p>
          {c.reviews.length > 0 && (
            <p className="text-[11px] text-gray-500 mt-0.5 flex items-center gap-1">
              <CheckCircle2 className="w-3 h-3" /> {c.reviews.length} review(s): {c.reviews.map((r) => r.decision).join(', ')}
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}
