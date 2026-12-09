import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Download, FileText, Sparkles } from 'lucide-react';
import { api, saveBlob, type QuickAdaptResponse } from '../lib/api';
import { useAction } from '../lib/hooks';
import { pct, toCsv } from '../lib/format';
import { Button, Card, Disclaimer, Empty, ErrorBox, Field, Input, Notice, PageHeader, Select, TextArea } from '../components/ui';
import { INDIAN_LANGUAGES } from './ProjectsPage';

const TEXT_EXT = /\.(txt|csv|json|md)$/i;
const BINARY_EXT = /\.(pdf|docx?|odt|rtf)$/i;

export default function QuickTranslatorPage() {
  const [name, setName] = useState('Custom Questionnaire');
  const [text, setText] = useState('');
  const [language, setLanguage] = useState('Hindi');
  const [population, setPopulation] = useState('Indian adults');
  const [construct, setConstruct] = useState('');
  const [fileNote, setFileNote] = useState<React.ReactNode>(null);
  const [result, setResult] = useState<QuickAdaptResponse | null>(null);

  const run = useAction(async () => {
    if (!text.trim()) throw new Error('Paste or load the questionnaire items first.');
    setResult(null);
    const res = await api.quickAdapt({
      name: name.trim() || 'Custom Questionnaire',
      raw_text: text,
      target_language: language,
      target_population: population.trim() || 'Indian adults',
      construct: construct.trim() || null,
    });
    setResult(res);
  });

  const onFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    setFileNote(null);
    if (!f) return;
    if (BINARY_EXT.test(f.name)) {
      setFileNote(
        <Notice tone="warning">
          PDF and Word files need server-side extraction. <Link to="/projects" className="underline">Create a project</Link> and upload the file on the project
          page — items are extracted there and fully tracked through review.
        </Notice>,
      );
      return;
    }
    if (!TEXT_EXT.test(f.name) && !f.type.startsWith('text/')) {
      setFileNote(<Notice tone="warning">Unsupported file type. Use .txt, .csv or .json here, or paste the items.</Notice>);
      return;
    }
    if (f.size > 50_000) {
      setFileNote(<Notice tone="warning">File is larger than the quick translator limit (50,000 characters). Create a project for larger instruments.</Notice>);
      return;
    }
    setText(await f.text());
    if (name === 'Custom Questionnaire') setName(f.name.replace(/\.[^.]+$/, ''));
    setFileNote(<Notice tone="success">Loaded {f.name}. Review the text below before translating.</Notice>);
  };

  const slug = (result?.instrument_name || 'quick_adapt').toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 60);

  const exportCsv = () => {
    if (!result) return;
    const rows: (string | number | null | undefined)[][] = [
      ['item_number', 'original_text', 'construct', 'adapted_text', 'back_translation', 'cultural_rationale', 'total_reward', 'risks', 'error'],
      ...result.items.map((it) => [
        it.item_number, it.original_text, it.construct, it.adapted_text, it.back_translation, it.cultural_rationale,
        typeof it.scores?.total_reward === 'number' ? it.scores.total_reward : '', (it.risks ?? []).join('; '), it.error,
      ]),
    ];
    saveBlob(new Blob([toCsv(rows)], { type: 'text/csv;charset=utf-8' }), `${slug}_${language.toLowerCase()}.csv`);
  };
  const exportJson = () => {
    if (!result) return;
    const payload = {
      ...result,
      target_language: language,
      target_population: population,
      disclaimer: 'AI-generated research candidates; not validated. Expert review and empirical psychometric evaluation are required.',
    };
    saveBlob(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }), `${slug}_${language.toLowerCase()}.json`);
  };

  return (
    <div className="space-y-6 max-w-6xl">
      <PageHeader
        title="Quick translator"
        subtitle="Draft adaptations for a short questionnaire (≤ 30 items) without creating a project. Nothing is stored."
      />
      <Disclaimer />
      <Notice>
        Quick drafts are <strong>not</strong> reviewed, versioned or audited. For a real adaptation study,{' '}
        <Link to="/projects" className="underline">create a project</Link> so items go through expert review and psychometric validation.
      </Notice>

      <Card title="Input" icon={<FileText className="w-4 h-4 text-indigo-400" />}>
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <Field label="Questionnaire name"><Input value={name} maxLength={255} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Target language">
              <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                {INDIAN_LANGUAGES.filter((l) => l !== 'English').map((l) => <option key={l}>{l}</option>)}
              </Select>
            </Field>
            <Field label="Target population"><Input value={population} onChange={(e) => setPopulation(e.target.value)} /></Field>
            <Field label="Construct"><Input value={construct} onChange={(e) => setConstruct(e.target.value)} placeholder="Optional" /></Field>
          </div>
          <Field label="Load from file" hint="Plain text, CSV or JSON. For PDF/DOCX, create a project and upload there.">
            <input
              type="file"
              accept=".txt,.csv,.json,.md,.pdf,.docx"
              onChange={(e) => void onFile(e)}
              className="block w-full text-xs text-gray-300 file:mr-3 file:px-3 file:py-2 file:rounded-lg file:border-0 file:bg-gray-700 file:text-white file:font-semibold hover:file:bg-gray-600"
            />
          </Field>
          {fileNote}
          <Field label="Items" hint="One item per line, optionally numbered.">
            <TextArea rows={8} maxLength={50000} value={text} onChange={(e) => setText(e.target.value)} placeholder={'1. Feeling nervous, anxious or on edge\n2. Not being able to stop or control worrying'} />
          </Field>
          <ErrorBox error={run.error} onDismiss={() => run.setError(null)} />
          <div className="flex justify-end">
            <Button variant="primary" busy={run.busy} onClick={() => void run.run()}>
              <Sparkles className="w-3.5 h-3.5" /> {run.busy ? 'Translating…' : 'Translate & adapt'}
            </Button>
          </div>
        </div>
      </Card>

      {result && (
        <Card
          title={`${result.instrument_name} → ${language}`}
          actions={
            <>
              <Button onClick={exportCsv}><Download className="w-3.5 h-3.5" /> CSV</Button>
              <Button onClick={exportJson}><Download className="w-3.5 h-3.5" /> JSON</Button>
            </>
          }
        >
          <div className="space-y-4">
            <p className="text-xs text-gray-500">
              {result.total_items} item(s) · provider <span className="font-mono">{result.provider}</span>
              {result.construct && <> · construct {result.construct}</>}
            </p>
            {result.warnings.length > 0 && (
              <Notice tone="warning">
                <ul className="list-disc pl-5">{result.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
              </Notice>
            )}
            {result.response_options.length > 0 && (
              <div className="text-xs p-3 rounded-xl bg-gray-900/60 border border-gray-800">
                <p className="text-gray-500 mb-1">Response options</p>
                <p className="text-gray-300">{result.response_options.join(' · ')}</p>
                {result.translated_response_options ? (
                  <p className="text-emerald-300 mt-1">{result.translated_response_options.join(' · ')}</p>
                ) : (
                  <p className="text-amber-300 mt-1">The AI provider could not translate the response options for {language}.</p>
                )}
              </div>
            )}
            {result.items.length === 0 ? (
              <Empty title="No items were detected in the input" />
            ) : (
              <div className="space-y-3">
                {result.items.map((it) => (
                  <div key={it.item_number} className="p-4 rounded-xl bg-gray-900/60 border border-gray-800 space-y-2">
                    <div className="flex items-start justify-between gap-3">
                      <p className="text-sm text-gray-200"><span className="font-mono text-gray-500 mr-2">#{it.item_number}</span>{it.original_text}</p>
                      {typeof it.scores?.total_reward === 'number' && (
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 shrink-0">
                          reward {pct(it.scores.total_reward)}
                        </span>
                      )}
                    </div>
                    {it.error || !it.adapted_text ? (
                      <p className="text-xs text-amber-300 flex items-start gap-1.5"><AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />{it.error ?? 'No adaptation returned.'}</p>
                    ) : (
                      <>
                        <p className="text-base font-semibold text-emerald-300">{it.adapted_text}</p>
                        {it.back_translation && <p className="text-xs text-gray-400"><strong>Back-translation:</strong> {it.back_translation}</p>}
                        {it.cultural_rationale && <p className="text-xs text-gray-400"><strong>Rationale:</strong> {it.cultural_rationale}</p>}
                        {it.risks && it.risks.length > 0 && <p className="text-xs text-rose-300"><strong>Risks:</strong> {it.risks.join('; ')}</p>}
                        {it.evidence && it.evidence.length > 0 && (
                          <p className="text-[11px] text-gray-500">Evidence: {it.evidence.map((e) => e.title).join(' · ')}</p>
                        )}
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}
