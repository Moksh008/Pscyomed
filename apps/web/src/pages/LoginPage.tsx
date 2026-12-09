import React, { useState } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { BrainCircuit, LogIn } from 'lucide-react';
import { errorMessage } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Button, Disclaimer, ErrorBox, Field, Input } from '../components/ui';

export function safeNext(next: string | null): string {
  // Only allow same-app relative paths to avoid open redirects.
  return next && next.startsWith('/') && !next.startsWith('//') ? next : '/';
}

export function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-[#0B0F19]">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-center gap-3 justify-center">
          <div className="p-2.5 rounded-xl bg-gradient-to-tr from-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-500/20">
            <BrainCircuit className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">IndoPsyche Adapt</h1>
            <p className="text-xs text-gray-400">Cultural adaptation of psychological instruments</p>
          </div>
        </div>
        <div className="glass-card rounded-2xl p-6 border border-gray-800 space-y-4">
          <div>
            <h2 className="text-lg font-bold text-white">{title}</h2>
            <p className="text-xs text-gray-400 mt-0.5">{subtitle}</p>
          </div>
          {children}
        </div>
        <Disclaimer compact />
      </div>
    </div>
  );
}

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to={next} replace />;

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate(next, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Sign in" subtitle="Use your research account to continue.">
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Email" required>
          <Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" required>
          <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorBox error={error} />
        <Button type="submit" variant="primary" busy={busy} className="w-full py-2.5">
          <LogIn className="w-4 h-4" /> Sign in
        </Button>
      </form>
      <p className="text-xs text-gray-400 text-center">
        No account?{' '}
        <Link to={`/register${params.get('next') ? `?next=${encodeURIComponent(next)}` : ''}`} className="text-indigo-400 hover:underline">
          Register
        </Link>
      </p>
    </AuthShell>
  );
}
