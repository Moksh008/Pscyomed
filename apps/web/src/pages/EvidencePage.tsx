import React, { useState } from 'react';
import { BookPlus, Search, Trash2 } from 'lucide-react';
import { api, type KnowledgeDoc, type KnowledgeDocIn } from '../lib/api';
import { useAction, useAsync } from '../lib/hooks';
import { useAuth } from '../lib/auth';
import { Button, Card, Empty, ErrorBox, Field, Input, Loading, Notice, PageHeader, Select, TextArea } from '../components/ui';
import { EvidenceDoc } from '../components/EvidenceDrawer';
import { INDIAN_LANGUAGES } from './ProjectsPage';

const SOURCE_TYPES: KnowledgeDocIn['source_type'][] = ['research_paper', 'guideline', 'lexicon', 'validation_study', 'other'];

function ContributeForm({ onAdded }: { onAdded: (d: KnowledgeDoc) => void }) {
  const empty = { title: '', content: '', source: '', source_type: 'research_paper' as KnowledgeDocIn['source_type'], language: 'Hindi', region: '', population: '', domain: '', year: '', keywords: '' };
  const [f, setF] = useState(empty);
  const set = (k: keyof typeof empty) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const save = useAction(async () => {
    const year = f.year.trim() ? Number(f.year) : null;
    if (year !== null && (!Number.isInteger(year) || year < 1800 || year > 2100)) throw new Error('Year must be between 1800 and 2100.');
    if (f.content.trim().length < 20) throw new Error('Content must be at least 20 characters.');
    const doc = await api.addDocument({
      title: f.title.trim(),
      content: f.content.trim(),
      source: f.source.trim(),
      source_type: f.source_type,
      language: f.language,
      region: f.region.trim() || null,
      population: f.population.trim() || null,
      domain: f.domain.trim() || null,
      year,
      keywords: f.keywords.split(',').map((k) => k.trim()).filter(Boolean),
    });
    setF(empty);
    onAdded(doc);
  });
  return (
    <form
      className="grid grid-cols-1 md:grid-cols-2 gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        void save.run();
      }}
    >
      <Field label="Title" required><Input required maxLength={500} value={f.title} onChange={set('title')} /></Field>
      <Field label="Source / citation" required hint="Full reference, DOI or URL"><Input required maxLength={500} value={f.source} onChange={set('source')} /></Field>
      <div className="md:col-span-2">
        <Field label="Content" required hint="Summary or excerpt (20–20,000 characters) the agents can retrieve as evidence.">
          <TextArea required rows={5} minLength={20} maxLength={20000} value={f.content} onChange={set('content')} />
        </Field>
      </div>
      <Field label="Type">
        <Select value={f.source_type} onChange={set('source_type')}>
          {SOURCE_TYPES.map((t) => <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>)}
        </Select>
      </Field>
      <Field label="Language">
        <Select value={f.language} onChange={set('language')}>
          {INDIAN_LANGUAGES.map((l) => <option key={l}>{l}</option>)}
        </Select>
      </Field>
      <Field label="Region"><Input value={f.region} onChange={set('region')} /></Field>
      <Field label="Population"><Input value={f.population} onChange={set('population')} /></Field>
      <Field label="Domain"><Input value={f.domain} onChange={set('domain')} placeholder="e.g. Idioms of distress" /></Field>
      <Field label="Year"><Input inputMode="numeric" value={f.year} onChange={set('year')} /></Field>
      <div className="md:col-span-2">
        <Field label="Keywords" hint="Comma-separated"><Input value={f.keywords} onChange={set('keywords')} /></Field>
      </div>
      <div className="md:col-span-2 space-y-3">
        <ErrorBox error={save.error} />
        <div className="flex justify-end">
          <Button type="submit" variant="primary" busy={save.busy}><BookPlus className="w-3.5 h-3.5" /> Add to knowledge base</Button>
        </div>
      </div>
    </form>
  );
}

export default function EvidencePage() {
  const { canReview } = useAuth();
  const [query, setQuery] = useState('');
  const [language, setLanguage] = useState('');
  const [sourceType, setSourceType] = useState('');
  const [population, setPopulation] = useState('');
  const [submitted, setSubmitted] = useState<{ q: string; language: string; source_type: string; population: string } | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [added, setAdded] = useState<string | null>(null);

  const docs = useAsync(() => api.listDocuments(), []);
  const results = useAsync(
    () => api.searchKnowledge({ ...submitted!, top_k: 20 }),
    [submitted],
    !!submitted,
  );
  const remove = useAction(async (d: KnowledgeDoc) => {
    if (!window.confirm(`Delete "${d.title}" from the knowledge base?`)) return;
    await api.deleteDocument(d.id);
    await docs.reload();
    if (submitted) await results.reload();
  });

  const shown = submitted ? results.data : docs.data;
  const state = submitted ? results : docs;

  return (
    <div className="space-y-6 max-w-6xl">
      <PageHeader
        title="Evidence explorer"
        subtitle="The knowledge base the cultural-research agent retrieves from: Indian literature, guidelines, lexicons and validation studies."
        actions={canReview && <Button variant="primary" onClick={() => setShowForm((s) => !s)}><BookPlus className="w-3.5 h-3.5" /> Contribute document</Button>}
      />

      {showForm && canReview && (
        <Card title="Contribute a document">
          <ContributeForm
            onAdded={(d) => {
              setAdded(d.title);
              setShowForm(false);
              void docs.reload();
            }}
          />
        </Card>
      )}
      {added && <Notice tone="success">Added “{added}” — it is immediately available for retrieval.</Notice>}

      <Card>
        <form
          className="grid grid-cols-1 md:grid-cols-[minmax(0,2fr)_1fr_1fr_1fr_auto] gap-3 items-end"
          onSubmit={(e) => {
            e.preventDefault();
            setSubmitted(query.trim() ? { q: query.trim(), language, source_type: sourceType, population: population.trim() } : null);
          }}
        >
          <Field label="Search">
            <Input value={query} maxLength={500} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. somatic idioms of anxiety, ghabrahat" />
          </Field>
          <Field label="Language boost">
            <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="">Any</option>
              {INDIAN_LANGUAGES.map((l) => <option key={l}>{l}</option>)}
            </Select>
          </Field>
          <Field label="Type">
            <Select value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
              <option value="">Any</option>
              {SOURCE_TYPES.map((t) => <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>)}
            </Select>
          </Field>
          <Field label="Population boost">
            <Input value={population} onChange={(e) => setPopulation(e.target.value)} />
          </Field>
          <Button type="submit" variant="primary" className="mb-0.5"><Search className="w-3.5 h-3.5" /> Search</Button>
        </form>
        {submitted && (
          <button className="mt-3 text-xs text-indigo-400 hover:underline" onClick={() => { setSubmitted(null); setQuery(''); }}>
            Clear search — show all documents
          </button>
        )}
      </Card>

      <ErrorBox error={state.error} onRetry={state.reload} />
      <ErrorBox error={remove.error} onDismiss={() => remove.setError(null)} />
      {state.loading && !shown ? (
        <Loading label={submitted ? 'Searching…' : 'Loading documents…'} />
      ) : shown && shown.length === 0 ? (
        <Empty title={submitted ? 'No matching evidence' : 'The knowledge base is empty'}>
          {submitted ? 'Try different keywords or remove filters.' : 'Contribute a document to get started.'}
        </Empty>
      ) : shown ? (
        <div className="space-y-3">
          <p className="text-xs text-gray-500">{submitted ? `${shown.length} result(s) for “${submitted.q}”, ranked by relevance (BM25, plus embedding similarity when enabled)` : `${shown.length} document(s)`}</p>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {shown.map((d) => (
              <div key={d.id} className="relative">
                <EvidenceDoc doc={d} />
                {d.user_contributed && canReview && (
                  <button
                    onClick={() => void remove.run(d)}
                    className="absolute bottom-3 right-3 p-1.5 rounded-lg text-gray-500 hover:text-rose-300 hover:bg-rose-500/10"
                    aria-label={`Delete ${d.title}`}
                    title="Delete (contributor or admin only)"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
