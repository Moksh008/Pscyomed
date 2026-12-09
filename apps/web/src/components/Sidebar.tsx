import React from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { BarChart3, BookOpen, FileSpreadsheet, FlaskConical, FolderOpen, Layers, LayoutDashboard, ShieldCheck, Sparkles } from 'lucide-react';
import { useLastProject } from '../lib/hooks';
import { ROLE_LABELS, useAuth } from '../lib/auth';
import { cx } from './ui';
import { SystemStatusCompact } from './SystemStatus';

interface NavItem {
  label: string;
  to: string;
  icon: React.ComponentType<{ className?: string }>;
  end?: boolean;
  tour?: string;
}

function NavList({ items, onNavigate }: { items: NavItem[]; onNavigate?: () => void }) {
  return (
    <nav className="mt-2 space-y-1">
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.label}
            to={item.to}
            end={item.end}
            data-tour={item.tour}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx(
                'flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all',
                isActive
                  ? 'bg-gradient-to-r from-indigo-600/90 to-purple-600/90 text-white shadow-md shadow-indigo-600/20'
                  : 'text-gray-400 hover:text-gray-200 hover:bg-gray-800/50',
              )
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span className="truncate">{item.label}</span>
          </NavLink>
        );
      })}
    </nav>
  );
}

export function Sidebar({ open, onNavigate }: { open: boolean; onNavigate?: () => void }) {
  const last = useLastProject();
  const { user, canReview } = useAuth();
  const location = useLocation();

  // Prefer the project in the URL, else the last opened project.
  const urlMatch = /^\/projects\/(\d+)/.exec(location.pathname);
  const projectId = urlMatch ? Number(urlMatch[1]) : last?.id;
  const projectName = urlMatch && last?.id !== Number(urlMatch[1]) ? null : last?.name;

  const core: NavItem[] = [
    { label: 'Dashboard', to: '/', icon: LayoutDashboard, end: true, tour: 'nav-dashboard' },
    { label: 'Research Projects', to: '/projects', icon: FileSpreadsheet, end: true, tour: 'nav-projects' },
    { label: 'Quick Translator', to: '/custom-translator', icon: Sparkles, tour: 'nav-translator' },
    { label: 'Evidence Explorer', to: '/evidence', icon: BookOpen, tour: 'nav-evidence' },
    { label: 'AI Experiments', to: '/experiments', icon: FlaskConical, tour: 'nav-experiments' },
  ];
  const admin: NavItem[] = user?.role === 'ADMIN' ? [{ label: 'Users', to: '/admin/users', icon: ShieldCheck }] : [];
  const projectNav: NavItem[] = projectId
    ? [
        { label: 'Overview', to: `/projects/${projectId}`, icon: FolderOpen, end: true },
        { label: 'Item Workspace', to: `/projects/${projectId}/workspace`, icon: Layers },
        { label: 'Psychometrics', to: `/projects/${projectId}/psychometrics`, icon: BarChart3 },
      ]
    : [];

  return (
    <aside
      className={cx(
        'w-64 shrink-0 glass-panel border-r border-gray-800/80 p-4 flex-col justify-between',
        'fixed md:sticky top-[61px] z-20 h-[calc(100vh-61px)] overflow-y-auto',
        open ? 'flex' : 'hidden md:flex',
      )}
    >
      <div className="space-y-6">
        <div>
          <p className="px-3 text-[10px] font-bold tracking-wider text-gray-500 uppercase">Core modules</p>
          <NavList items={core} onNavigate={onNavigate} />
        </div>

        <div className="pt-4 border-t border-gray-800/80" data-tour="project-tools">
          <p className="px-3 text-[10px] font-bold tracking-wider text-gray-500 uppercase">
            {projectId ? 'Current project' : 'Project tools'}
          </p>
          {projectId ? (
            <>
              <p className="px-3 mt-1 text-xs text-indigo-300 truncate" title={projectName ?? undefined}>
                {projectName ?? `Project #${projectId}`}
              </p>
              <NavList items={projectNav} onNavigate={onNavigate} />
            </>
          ) : (
            <p className="px-3 mt-2 text-[11px] text-gray-500">
              Open a project from <strong className="text-gray-400">Research Projects</strong> to access its item workspace and psychometrics.
            </p>
          )}
        </div>

        {admin.length > 0 && (
          <div className="pt-4 border-t border-gray-800/80">
            <p className="px-3 text-[10px] font-bold tracking-wider text-gray-500 uppercase">Administration</p>
            <NavList items={admin} onNavigate={onNavigate} />
          </div>
        )}
      </div>

      <div className="mt-6 space-y-3">
      <div data-tour="status"><SystemStatusCompact /></div>
      {user && (
        <div className="p-3 rounded-xl bg-indigo-950/30 border border-indigo-800/30 text-xs text-indigo-300">
          <div className="font-semibold flex items-center justify-between gap-2">
            <span className="truncate">{ROLE_LABELS[user.role] ?? user.role}</span>
            <span className="text-[10px] bg-indigo-500/20 px-1.5 py-0.5 rounded text-indigo-300">{user.role}</span>
          </div>
          <p className="text-[11px] text-indigo-400/80 mt-1">
            {canReview
              ? 'You can review, edit and approve adaptations.'
              : 'Read-only for expert review: you can run adaptations and analyses but cannot review or edit.'}
          </p>
        </div>
      )}
      </div>
    </aside>
  );
}
