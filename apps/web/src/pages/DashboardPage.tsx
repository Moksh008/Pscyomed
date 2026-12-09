import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, FolderPlus, Sparkles } from 'lucide-react';
import { api, type Project } from '../lib/api';
import { useAsync } from '../lib/hooks';
import { useAuth } from '../lib/auth';
import { date } from '../lib/format';
import { SystemStatusCard } from '../components/SystemStatus';
import { Card, Disclaimer, Empty, ErrorBox, Loading, PageHeader, ProgressBar, Stat, StatusBadge } from '../components/ui';

function totals(projects: Project[]) {
  return projects.reduce(
    (acc, p) => {
      const s = p.stats;
      if (!s) return acc;
      acc.items += s.items;
      acc.withCandidates += s.items_with_candidates;
      acc.approved += s.approved_items;
      acc.revision += s.items_needing_revision;
      acc.reviews += s.reviews;
      return acc;
    },
    { items: 0, withCandidates: 0, approved: 0, revision: 0, reviews: 0 },
  );
}

export default function DashboardPage() {
  const { user } = useAuth();
  const projects = useAsync(() => api.listProjects(), []);

  const list = projects.data ?? [];
  const t = totals(list);

  return (
    <div className="space-y-6 max-w-7xl">
      <PageHeader
        title={`Welcome${user ? `, ${user.full_name.split(' ')[0]}` : ''}`}
        subtitle="Overview of your adaptation projects and expert-review progress."
        actions={
          <>
            <Link to="/custom-translator" className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gray-800 text-gray-200 hover:bg-gray-700 border border-gray-700">
              <Sparkles className="w-3.5 h-3.5" /> Quick translator
            </Link>
            <Link to="/projects" className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-indigo-600 to-purple-600 text-white">
              <FolderPlus className="w-3.5 h-3.5" /> New project
            </Link>
          </>
        }
      />

      <Disclaimer />

      <ErrorBox error={projects.error} onRetry={projects.reload} />

      {projects.loading && !projects.data ? (
        <Loading label="Loading projects…" />
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <Stat label="Projects" value={list.length} />
            <Stat label="Items" value={t.items} />
            <Stat label="Items with AI candidates" value={t.withCandidates} accent="text-indigo-300" />
            <Stat label="Approved items" value={t.approved} accent="text-emerald-300" hint={t.revision ? `${t.revision} need revision` : undefined} />
            <Stat label="Expert reviews" value={t.reviews} accent="text-purple-300" />
          </div>

          <Card title="Projects" actions={<Link to="/projects" className="text-xs text-indigo-400 hover:underline">All projects</Link>}>
            {list.length === 0 ? (
              <Empty title="No projects yet">
                <Link to="/projects" className="text-indigo-400 underline">Create a project</Link> to upload an instrument and start adapting items.
              </Empty>
            ) : (
              <div className="space-y-3">
                {list.slice(0, 8).map((p) => {
                  const s = p.stats;
                  return (
                    <Link
                      key={p.id}
                      to={`/projects/${p.id}`}
                      className="block p-4 rounded-xl bg-gray-900/60 border border-gray-800 hover:border-indigo-500/40 transition-all"
                    >
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div className="min-w-0">
                          <p className="text-sm font-semibold text-white truncate">{p.name}</p>
                          <p className="text-xs text-gray-400">
                            {p.source_language} → {p.target_language} · {p.target_population} · created {date(p.created_at)}
                          </p>
                        </div>
                        <div className="flex items-center gap-3">
                          <StatusBadge status={p.status} />
                          <ArrowRight className="w-4 h-4 text-gray-500" />
                        </div>
                      </div>
                      {s && s.items > 0 ? (
                        <div className="mt-3 space-y-1">
                          <ProgressBar value={s.approved_items} max={s.items} />
                          <p className="text-[11px] text-gray-500">
                            {s.approved_items}/{s.items} items approved · {s.items_with_candidates} with candidates · {s.reviews} reviews
                            {s.items_needing_revision > 0 && ` · ${s.items_needing_revision} need revision`}
                          </p>
                        </div>
                      ) : (
                        <p className="mt-2 text-[11px] text-gray-500">No items yet — add an instrument.</p>
                      )}
                    </Link>
                  );
                })}
              </div>
            )}
          </Card>
        </>
      )}

      <SystemStatusCard />
    </div>
  );
}
