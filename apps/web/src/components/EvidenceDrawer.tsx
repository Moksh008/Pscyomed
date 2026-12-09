import React, { useState } from 'react';
import { BookOpen, ChevronDown, ChevronUp, Tag } from 'lucide-react';
import type { KnowledgeDoc } from '../lib/api';
import { cx } from './ui';

export function EvidenceDoc({ doc, cited }: { doc: KnowledgeDoc; cited?: boolean }) {
  const [open, setOpen] = useState(false);
  const long = doc.content.length > 280;
  return (
    <div className={cx('p-3.5 rounded-xl bg-gray-900/70 border space-y-2', cited ? 'border-emerald-500/40' : 'border-gray-800/80')}>
      <div className="flex items-start justify-between gap-2">
        <h4 className="text-xs font-semibold text-indigo-300 leading-snug">{doc.title}</h4>
        <div className="flex items-center gap-1.5 shrink-0">
          {cited && <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">cited</span>}
          {typeof doc.relevance === 'number' && (
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-500/10 text-indigo-300 border border-indigo-500/20" title={typeof doc.score === "number" ? `Relative retrieval relevance (raw score ${doc.score.toFixed(2)})` : "Relative retrieval relevance"}>
              rel {doc.relevance.toFixed(2)}
            </span>
          )}
        </div>
      </div>
      <p className="text-xs text-gray-300 leading-relaxed">{open || !long ? doc.content : `${doc.content.slice(0, 280)}…`}</p>
      {long && (
        <button onClick={() => setOpen((o) => !o)} className="text-[11px] text-indigo-400 hover:underline inline-flex items-center gap-1">
          {open ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />} {open ? 'Show less' : 'Show more'}
        </button>
      )}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-gray-500">
        <span className="font-mono text-gray-600">{doc.id}</span>
        <span>{doc.source_type.replace(/_/g, ' ')}</span>
        {doc.language && <span>{doc.language}</span>}
        {doc.region && <span>{doc.region}</span>}
        {doc.population && <span>{doc.population}</span>}
        {doc.year && <span>{doc.year}</span>}
        {doc.user_contributed && <span className="text-purple-300">user-contributed</span>}
      </div>
      <p className="text-[10px] text-gray-400 italic">{doc.source}</p>
      {doc.keywords && doc.keywords.length > 0 && (
        <p className="text-[10px] text-gray-500 flex items-center gap-1">
          <Tag className="w-3 h-3" /> {doc.keywords.join(', ')}
        </p>
      )}
    </div>
  );
}

export function EvidenceDrawer({ docs, citedIds = [] }: { docs: KnowledgeDoc[]; citedIds?: string[] }) {
  const cited = new Set(citedIds);
  const sorted = [...docs].sort((a, b) => Number(cited.has(b.id)) - Number(cited.has(a.id)));
  const missing = citedIds.filter((id) => !docs.some((d) => d.id === id));
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <BookOpen className="w-4 h-4 text-indigo-400" />
        <h4 className="text-sm font-semibold text-white">Retrieved evidence for this run</h4>
        <span className="text-[10px] text-gray-500">({docs.length})</span>
      </div>
      {docs.length === 0 ? (
        <p className="text-xs text-gray-500">No evidence documents were retrieved for this run.</p>
      ) : (
        <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
          {sorted.map((d) => (
            <EvidenceDoc key={d.id} doc={d} cited={cited.has(d.id)} />
          ))}
        </div>
      )}
      {missing.length > 0 && (
        <p className="text-[11px] text-amber-300">Cited but not in this run's retrieval: {missing.join(', ')}</p>
      )}
    </div>
  );
}
