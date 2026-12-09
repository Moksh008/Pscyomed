import React, { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { UserPlus } from 'lucide-react';
import { api, errorMessage } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Button, ErrorBox, Field, Input, Notice } from '../components/ui';
import { AuthShell, safeNext } from './LoginPage';

export default function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const [form, setForm] = useState({ full_name: '', email: '', organization: '', password: '', confirm: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registrationOpen, setRegistrationOpen] = useState<boolean | null>(null);

  useEffect(() => {
    api
      .health()
      .then((h) => setRegistrationOpen(h.registration_open))
      .catch(() => setRegistrationOpen(null));
  }, []);

  if (user) return <Navigate to={next} replace />;

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (form.password.length < 8) return setError('Password must be at least 8 characters.');
    if (form.password !== form.confirm) return setError('Passwords do not match.');
    setBusy(true);
    setError(null);
    try {
      await register({
        email: form.email.trim(),
        full_name: form.full_name.trim(),
        password: form.password,
        organization: form.organization.trim() || null,
      });
      navigate(next, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Create an account" subtitle="The first account on a new installation becomes the administrator; later accounts start as researchers.">
      {registrationOpen === false && (
        <Notice tone="warning">Self-registration is disabled on this server (unless no accounts exist yet). Ask an administrator for an account.</Notice>
      )}
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Full name" required>
          <Input required maxLength={255} autoComplete="name" value={form.full_name} onChange={set('full_name')} />
        </Field>
        <Field label="Email" required>
          <Input type="email" required autoComplete="email" value={form.email} onChange={set('email')} />
        </Field>
        <Field label="Organisation">
          <Input maxLength={255} autoComplete="organization" value={form.organization} onChange={set('organization')} />
        </Field>
        <Field label="Password" required hint="8–128 characters">
          <Input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={form.password} onChange={set('password')} />
        </Field>
        <Field label="Confirm password" required>
          <Input type="password" required autoComplete="new-password" value={form.confirm} onChange={set('confirm')} />
        </Field>
        <ErrorBox error={error} />
        <Button type="submit" variant="primary" busy={busy} className="w-full py-2.5">
          <UserPlus className="w-4 h-4" /> Create account
        </Button>
      </form>
      <p className="text-xs text-gray-400 text-center">
        Already registered?{' '}
        <Link to="/login" className="text-indigo-400 hover:underline">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}
