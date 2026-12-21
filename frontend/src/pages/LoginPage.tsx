import { useDeferredValue, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';
import { useDevLogin, useDevUsers } from '../api/auth';
import { ErrorState, LoadingState } from '../components/States';
import { SimulatedBadge } from '../components/badges';
import type { Role } from '../stores/session';

const ROLES: (Role | null)[] = [null, 'student', 'staff', 'disabled', 'admin'];

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/';
  const [role, setRole] = useState<Role | null>(null);
  const [search, setSearch] = useState('');
  const users = useDevUsers(role, useDeferredValue(search.trim()));
  const login = useDevLogin();
  const error = login.error ?? users.error;

  return (
    <div className="mx-auto max-w-2xl px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-bold">{t('auth.chooseUser')}</h1>
        <SimulatedBadge />
      </div>
      <p className="mb-4 text-sm text-fg-muted">{t('auth.devHint')}</p>

      <div role="group" aria-label={t('auth.roleFilter')} className="mb-3 flex flex-wrap gap-2">
        {ROLES.map((r) => (
          <button
            key={r ?? 'all'}
            type="button"
            onClick={() => setRole(r)}
            aria-pressed={role === r}
            className={`rounded-lg border border-line min-h-10 px-3 text-sm font-semibold ${
              role === r ? 'bg-accent text-accent-fg' : 'bg-surface-raised hover:bg-surface'
            }`}
          >
            {t(`auth.roles.${r ?? 'all'}`)}
          </button>
        ))}
      </div>
      <input
        type="search"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        maxLength={100}
        placeholder={t('auth.search')}
        aria-label={t('auth.search')}
        className="mb-4 w-full rounded-lg border border-line bg-surface-raised px-3 py-2 text-base"
      />

      {error && (
        <div className="mb-4">
          <ErrorState
            error={error}
            onRetry={login.error ? undefined : () => void users.refetch()}
          />
        </div>
      )}
      {users.isPending && <LoadingState />}
      {users.data?.length === 0 && <p className="text-fg-muted">{t('auth.empty')}</p>}
      <ul className="grid gap-2 sm:grid-cols-2">
        {users.data?.map((user) => (
          <li key={user.id}>
            <button
              type="button"
              disabled={login.isPending}
              onClick={() =>
                login.mutate(user.id, { onSuccess: () => void navigate(from, { replace: true }) })
              }
              className="w-full rounded-xl border border-line bg-surface-raised p-3 text-left hover:border-accent disabled:opacity-60"
            >
              <span className="block truncate font-semibold">{user.full_name}</span>
              <span className="block text-sm text-fg-muted">
                {t(`auth.roles.${user.role}`)} · {user.plate_number}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
