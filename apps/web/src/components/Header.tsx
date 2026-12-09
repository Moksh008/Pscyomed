import React from 'react';
import { useNavigate } from 'react-router-dom';
import { BrainCircuit, Compass, LogOut, Menu, UserCircle2 } from 'lucide-react';
import { useTour } from './Tour';
import { ROLE_LABELS, useAuth } from '../lib/auth';
import { forgetProject } from '../lib/hooks';

export function Header({ onToggleSidebar }: { onToggleSidebar?: () => void }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const tour = useTour();

  const onLogout = () => {
    logout();
    forgetProject();
    navigate('/login', { replace: true });
  };

  return (
    <header className="sticky top-0 z-30 w-full glass-panel border-b border-gray-800/80 px-4 md:px-6 py-3 flex items-center justify-between gap-4">
      <div className="flex items-center gap-3 min-w-0">
        {onToggleSidebar && (
          <button onClick={onToggleSidebar} className="md:hidden p-2 rounded-lg text-gray-400 hover:text-white hover:bg-gray-800" aria-label="Toggle navigation">
            <Menu className="w-5 h-5" />
          </button>
        )}
        <div className="p-2 rounded-xl bg-gradient-to-tr from-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-500/20">
          <BrainCircuit className="w-5 h-5" />
        </div>
        <div className="min-w-0">
          <h1 className="text-lg font-bold tracking-tight text-white leading-tight">IndoPsyche Adapt</h1>
          <p className="text-[11px] text-gray-400 truncate hidden sm:block">
            AI-assisted cultural adaptation of psychological instruments — with expert review &amp; psychometric validation
          </p>
        </div>
      </div>

      {user && (
        <div className="flex items-center gap-2 text-xs">
          <button
            onClick={tour.start}
            data-tour="help"
            title="Take a quick tour of the platform"
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-indigo-200 hover:text-white bg-indigo-500/10 hover:bg-indigo-500/20 border border-indigo-500/30"
          >
            <Compass className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Tour</span>
          </button>
          <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-gray-800/60 border border-gray-700">
            <UserCircle2 className="w-4 h-4 text-indigo-400" />
            <div className="leading-tight">
              <p className="font-semibold text-white">{user.full_name}</p>
              <p className="text-[10px] text-gray-400">{ROLE_LABELS[user.role] ?? user.role}</p>
            </div>
          </div>
          <button
            onClick={onLogout}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-gray-300 hover:text-white bg-gray-800/60 hover:bg-gray-700 border border-gray-700"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      )}
    </header>
  );
}
