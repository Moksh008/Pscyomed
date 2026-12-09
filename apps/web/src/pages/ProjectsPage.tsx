import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FolderPlus, Plus, X } from 'lucide-react';
import { api, errorMessage, type ProjectCreate } from '../lib/api';
import { useAsync } from '../lib/hooks';
import { date } from '../lib/format';
import { Button, Card, Empty, ErrorBox, Field, Input, Loading, PageHeader, ProgressBar, Select, StatusBadge, TextArea } from '../components/ui';

export const INDIAN_LANGUAGES = [
  'Hindi', 'Bengali', 'Marathi', 'Telugu', 'Tamil', 'Gujarati', 'Urdu', 'Kannada', 'Odia', 'Malayalam',
  'Punjabi', 'Assamese', 'Maithili', 'Santali', 'Kashmiri', 'Nepali', 'Konkani', 'Sindhi', 'Dogri', 'Manipuri',
  'Bodo', 'Sanskrit', 'English',
];

const EMPTY: Required<Omit<ProjectCreate, 'source_language'>> = {
  name: '',
  description: '',
  target_language: 'Hindi',
  target_population: 'Indian university students',
  region: 'India',
  construct: '',
};

function CreateProjectForm({ onCancel }: { onCancel: () => void }) {
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const p = await api.createProject({
        name: form.name.trim(),
        description: form.description?.trim() || null,
        source_language: 'English',
        target_language: form.target_language,
        target_population: form.target_population.trim() || EMPTY.target_population,
        region: form.region.trim() || 'India',
        construct: form.construct?.trim() || null,
      });
      navigate(`/projects/${p.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Card title="New adaptation project" icon={<FolderPlus className="w-4 h-4 text-indigo-400" />} actions={<Button variant="ghost" onClick={onCancel}><X className="w-4 h-4" /></Button>}>
      <form onSubmit={onSubmit} className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Field label="Project name" required>
          <Input required maxLength={255} value={form.name} onChange={set('name')} placeholder="e.g. GAD-7 Hindi adaptation for students" />
        </Field>
        <Field label="Construct" hint="e.g. Generalized anxiety, Depression">
          <Input maxLength={255} value={form.construct ?? ''} onChange={set('construct')} />
        </Field>
        <Field label="Target language" required hint="Source language is English">
          <Select value={form.target_language} onChange={set('target_language')}>
            {INDIAN_LANGUAGES.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </Select>
        </Field>
        <Field label="Target population">
          <Input maxLength={255} value={form.target_population} onChange={set('target_population')} />
        </Field>
        <Field label="Region">
          <Input maxLength={128} value={form.region} onChange={set('region')} placeholder="e.g. Uttar Pradesh, North India" />
        </Field>
        <div className="md:col-span-2">
          <Field label="Description">
            <TextArea rows={3} maxLength={5000} value={form.description ?? ''} onChange={set('description')} />
          </Field>
        </div>
        <div className="md:col-span-2 space-y-3">
          <ErrorBox error={error} />
          <div className="flex justify-end gap-2">
            <Button onClick={onCancel}>Cancel</Button>
            <Button type="submit" variant="primary" busy={busy}>
              <Plus className="w-3.5 h-3.5" /> Create project
            </Button>
          </div>
        </div>
      </form>
    </Card>
  );
}

export default function ProjectsPage() {
  const projects = useAsync(() => api.listProjects(), []);
  const [creating, setCreating] = useState(false);
  const list = projects.data ?? [];

  return (
    <div className="space-y-6 max-w-7xl">
      <PageHeader
        title="Research projects"
        subtitle="Each project adapts one or more instruments into a target language for a defined population."
        actions={
          !creating && (
            <Button variant="primary" onClick={() => setCreating(true)}>
              <Plus className="w-3.5 h-3.5" /> New project
            </Button>
          )
        }
      />

      {creating && <CreateProjectForm onCancel={() => setCreating(false)} />}

      <ErrorBox error={projects.error} onRetry={projects.reload} />

      {projects.loading && !projects.data ? (
        <Loading label="Loading projects…" />
      ) : list.length === 0 && !projects.error ? (
        <Empty title="No projects yet">Create your first project to start adapting an instrument.</Empty>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {list.map((p) => (
            <Link key={p.id} to={`/projects/${p.id}`} className="glass-card rounded-2xl p-5 border border-gray-800 hover:border-indigo-500/40 transition-all space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="text-base font-semibold text-white truncate">{p.name}</h3>
                  <p className="text-xs text-gray-400">
                    {p.source_language} → <span className="text-indigo-300">{p.target_language}</span> · {p.region}
                  </p>
                </div>
                <StatusBadge status={p.status} />
              </div>
              {p.description && <p className="text-xs text-gray-400 line-clamp-2">{p.description}</p>}
              <div className="text-xs text-gray-500 flex flex-wrap gap-x-4 gap-y-1">
                <span>Population: <span className="text-gray-300">{p.target_population}</span></span>
                {p.construct && <span>Construct: <span className="text-gray-300">{p.construct}</span></span>}
                <span>Created {date(p.created_at)}</span>
              </div>
              {p.stats && (
                <div className="space-y-1">
                  <ProgressBar value={p.stats.approved_items} max={p.stats.items} />
                  <p className="text-[11px] text-gray-500">
                    {p.stats.instruments} instrument(s) · {p.stats.items} items · {p.stats.approved_items} approved · {p.stats.reviews} reviews
                  </p>
                </div>
              )}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
