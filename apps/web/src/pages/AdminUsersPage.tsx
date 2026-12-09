import React, { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { api, errorMessage, type Role, type User } from '../lib/api';
import { useAsync } from '../lib/hooks';
import { ROLE_LABELS, useAuth } from '../lib/auth';
import { date } from '../lib/format';
import { Card, Empty, ErrorBox, Loading, PageHeader, Select, Spinner, cx } from '../components/ui';

const ROLES: Role[] = ['ADMIN', 'RESEARCHER', 'CLINICIAN', 'LINGUIST', 'AI_RESEARCHER'];

function UserRow({ u, isSelf, onSaved }: { u: User; isSelf: boolean; onSaved: (u: User) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const update = async (body: { role?: Role; is_active?: boolean }) => {
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.updateUser(u.id, body));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <tr className={cx('border-b border-gray-800/60', !u.is_active && 'opacity-60')}>
        <td className="py-2 pr-3">
          <p className="font-semibold text-white">
            {u.full_name} {isSelf && <span className="text-[10px] text-indigo-300 ml-1">YOU</span>}
          </p>
          <p className="text-gray-500">{u.email}</p>
        </td>
        <td className="py-2 pr-3 text-gray-400">{u.organization ?? '—'}</td>
        <td className="py-2 pr-3">
          <Select
            aria-label={`Role of ${u.full_name}`}
            className="w-auto text-xs py-1.5"
            value={u.role}
            disabled={busy}
            onChange={(e) => void update({ role: e.target.value as Role })}
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>{ROLE_LABELS[r] ?? r}</option>
            ))}
          </Select>
        </td>
        <td className="py-2 pr-3">
          <label className="inline-flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              className="accent-emerald-500"
              checked={u.is_active}
              disabled={busy}
              onChange={(e) => void update({ is_active: e.target.checked })}
            />
            <span className={u.is_active ? 'text-emerald-300' : 'text-gray-500'}>{u.is_active ? 'Active' : 'Disabled'}</span>
            {busy && <Spinner className="w-3.5 h-3.5 text-gray-400" />}
          </label>
        </td>
        <td className="py-2 text-gray-500 whitespace-nowrap">{date(u.created_at)}</td>
      </tr>
      {error && (
        <tr>
          <td colSpan={5} className="pb-2">
            <ErrorBox error={error} onDismiss={() => setError(null)} />
          </td>
        </tr>
      )}
    </>
  );
}

export default function AdminUsersPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const users = useAsync(() => api.listUsers(), [], isAdmin);

  if (!isAdmin) return <ErrorBox error="Only administrators can manage users." />;

  const list = users.data ?? [];
  return (
    <div className="space-y-6 max-w-6xl">
      <PageHeader title="User management" subtitle="Assign roles and enable or disable accounts. You cannot demote or disable your own account." />
      <ErrorBox error={users.error} onRetry={users.reload} />
      <Card title={`Users${users.data ? ` (${list.length})` : ''}`} icon={<ShieldCheck className="w-4 h-4 text-indigo-400" />}>
        {users.loading && !users.data ? (
          <Loading label="Loading users…" />
        ) : list.length === 0 ? (
          <Empty title="No users found" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-gray-500 border-b border-gray-800">
                  <th className="py-2 pr-3">User</th>
                  <th className="py-2 pr-3">Organization</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Registered</th>
                </tr>
              </thead>
              <tbody>
                {list.map((u) => (
                  <UserRow
                    key={u.id}
                    u={u}
                    isSelf={u.id === user?.id}
                    onSaved={(nu) => users.setData((prev) => prev?.map((x) => (x.id === nu.id ? nu : x)))}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-[11px] text-gray-500">
          Reviewer roles (Administrator, Researcher, Clinician, Linguist) can review, edit and approve adaptations; AI Researchers have read-only review access.
        </p>
      </Card>
    </div>
  );
}
