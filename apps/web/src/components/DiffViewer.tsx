import React, { useMemo } from 'react';

type Token = { text: string; kind: 'same' | 'added' | 'removed' };

const tokenize = (s: string) => s.split(/(\s+)/).filter((t) => t.length > 0);
const norm = (t: string) => t.toLowerCase().replace(/[^\p{L}\p{N}']/gu, '');

/** Word-level LCS diff (whitespace preserved). */
export function wordDiff(a: string, b: string): { left: Token[]; right: Token[] } {
  const A = tokenize(a);
  const B = tokenize(b);
  const n = A.length;
  const m = B.length;
  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      dp[i][j] = norm(A[i]) === norm(B[j]) ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const left: Token[] = [];
  const right: Token[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (norm(A[i]) === norm(B[j])) {
      left.push({ text: A[i], kind: 'same' });
      right.push({ text: B[j], kind: 'same' });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      left.push({ text: A[i++], kind: /^\s+$/.test(A[i - 1]) ? 'same' : 'removed' });
    } else {
      right.push({ text: B[j++], kind: /^\s+$/.test(B[j - 1]) ? 'same' : 'added' });
    }
  }
  while (i < n) left.push({ text: A[i], kind: /^\s+$/.test(A[i++]) ? 'same' : 'removed' });
  while (j < m) right.push({ text: B[j], kind: /^\s+$/.test(B[j++]) ? 'same' : 'added' });
  return { left, right };
}

function Tokens({ tokens }: { tokens: Token[] }) {
  return (
    <>
      {tokens.map((t, i) =>
        t.kind === 'same' ? (
          <span key={i}>{t.text}</span>
        ) : (
          <mark
            key={i}
            className={t.kind === 'removed' ? 'bg-rose-500/20 text-rose-200 rounded px-0.5' : 'bg-amber-500/20 text-amber-100 rounded px-0.5'}
          >
            {t.text}
          </mark>
        ),
      )}
    </>
  );
}

interface DiffViewerProps {
  originalText: string;
  adaptedText: string;
  /** The generator's own back-translation. */
  backTranslation: string;
  /** Back-translation from a separate MT model; preferred for the diff when present. */
  independentBackTranslation?: string | null;
  sourceLanguage?: string;
  targetLanguage?: string;
}

/**
 * Side-by-side original vs adapted item, both back-translations, and a word diff between the
 * original and the back-translation (independent MT when available, else the generator's own),
 * highlighting meaning that may have been lost or added.
 */
export function DiffViewer({
  originalText, adaptedText, backTranslation, independentBackTranslation, sourceLanguage = 'English', targetLanguage = 'Target language',
}: DiffViewerProps) {
  const independent = independentBackTranslation?.trim() || '';
  const compareWith = independent || backTranslation || '';
  const diff = useMemo(() => wordDiff(originalText, compareWith), [originalText, compareWith]);
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div className="p-4 rounded-xl bg-gray-900/80 border border-gray-800 space-y-2">
          <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase">Original ({sourceLanguage})</p>
          <p className="text-base font-semibold text-white leading-relaxed">{originalText}</p>
        </div>
        <div className="p-4 rounded-xl bg-indigo-950/20 border border-indigo-800/40 space-y-2">
          <p className="text-[10px] font-bold tracking-wider text-indigo-400 uppercase">Adapted ({targetLanguage})</p>
          <p className="text-lg font-bold text-emerald-300 leading-relaxed">{adaptedText}</p>
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
        <div className="p-3 rounded-xl bg-gray-900/60 border border-gray-800 space-y-1">
          <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase" title="Back-translation written by the model that produced this candidate">
            Generator&apos;s back-translation
          </p>
          <p className="text-gray-300 leading-relaxed">{backTranslation || <span className="text-xs text-gray-500">None provided.</span>}</p>
        </div>
        <div className="p-3 rounded-xl bg-gray-900/60 border border-gray-800 space-y-1">
          <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase" title="Produced by a separate machine-translation model; the reward engine scores semantic equivalence with this one when present">
            Independent MT back-translation
          </p>
          <p className="text-gray-300 leading-relaxed">
            {independent || <span className="text-xs text-gray-500">Not available (no MT translator configured, or translation failed).</span>}
          </p>
        </div>
      </div>
      <div className="p-4 rounded-xl bg-gray-900/60 border border-gray-800 space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <p className="text-[10px] font-bold tracking-wider text-gray-500 uppercase">
            Original vs {independent ? 'independent MT' : "generator's"} back-translation
          </p>
          <div className="flex gap-3 text-[10px] text-gray-500">
            <span><mark className="bg-rose-500/20 text-rose-200 rounded px-1">word</mark> only in original</span>
            <span><mark className="bg-amber-500/20 text-amber-100 rounded px-1">word</mark> only in back-translation</span>
          </div>
        </div>
        {compareWith ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm leading-relaxed">
            <p className="text-gray-300"><Tokens tokens={diff.left} /></p>
            <p className="text-gray-300"><Tokens tokens={diff.right} /></p>
          </div>
        ) : (
          <p className="text-xs text-amber-300">No back-translation available — semantic equivalence cannot be checked.</p>
        )}
      </div>
    </div>
  );
}
