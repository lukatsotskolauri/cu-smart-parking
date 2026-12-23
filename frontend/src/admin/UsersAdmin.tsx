import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAdminUsers, useChangeTrust, type AdminUser } from '../api/admin';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { useExplain } from '../lib/useExplain';
import { SECONDARY_BUTTON, SMALL_BUTTON } from '../components/buttons';
import { VipMark } from '../map/glyphs';
import { INPUT } from './parts';

/** Drivers with their trust score and cluster; the score can be set by hand, with a reason. */
export function UsersAdmin() {
  const { t } = useTranslation();
  const [q, setQ] = useState('');
  const users = useAdminUsers(q.trim());
  const [editing, setEditing] = useState<number | null>(null);

  return (
    <div className="grid gap-3">
      <label className="grid gap-1 text-sm font-semibold">
        {t('admin.users.search')}
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={t('admin.users.searchHint')}
          className={`${INPUT} font-normal`}
        />
      </label>
      {users.error ? (
        <ErrorState error={users.error} onRetry={() => void users.refetch()} />
      ) : !users.data ? (
        <LoadingState shape="list" />
      ) : users.data.length === 0 ? (
        <EmptyState art="search" text={t('admin.users.empty')} />
      ) : (
        <ul className="stagger grid gap-2">
          {users.data.map((user) => (
            <UserRow
              key={user.id}
              user={user}
              isEditing={editing === user.id}
              onEdit={() => setEditing(editing === user.id ? null : user.id)}
              onDone={() => setEditing(null)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function UserRow({
  user,
  isEditing,
  onEdit,
  onDone,
}: {
  user: AdminUser;
  isEditing: boolean;
  onEdit: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const explain = useExplain();
  const low = user.trust_score < 50;
  return (
    <li className="grid gap-2 rounded-control border border-line bg-surface-raised p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <div className="min-w-0 flex-1 max-sm:basis-full">
          <p className="font-semibold break-words">
            {user.full_name}
            {user.is_vip_member && (
              <span className="ml-2 inline-flex items-center gap-1 rounded-full border border-vip px-2 align-middle text-xs">
                <VipMark size={12} /> VIP
              </span>
            )}
          </p>
          <p className="text-sm break-words text-fg-muted">
            {t(`admin.users.roles.${user.role}`)} · {user.plate} ·{' '}
            {user.cluster_name ? explain(user.cluster_name) : t('admin.users.noCluster')} ·{' '}
            {t('admin.users.noShows', { count: user.no_shows })}
          </p>
        </div>
        <span
          className={`rounded-chip px-2 py-0.5 font-bold tabular-nums ${
            low ? 'bg-status-occupied text-status-occupied-fg' : 'border border-line'
          }`}
          title={t('admin.users.trust')}
        >
          {t('admin.users.score', { score: user.trust_score })}
        </span>
        <button
          type="button"
          aria-expanded={isEditing}
          onClick={onEdit}
          aria-label={t('admin.users.adjustOf', { name: user.full_name })}
          className={SMALL_BUTTON}
        >
          {t('admin.users.adjust')}
        </button>
      </div>
      {isEditing && <TrustForm user={user} onDone={onDone} />}
    </li>
  );
}

function TrustForm({ user, onDone }: { user: AdminUser; onDone: () => void }) {
  const { t } = useTranslation();
  const change = useChangeTrust();
  const [score, setScore] = useState(String(user.trust_score));
  const [reason, setReason] = useState('');
  const number = Number(score);
  const valid =
    score.trim() !== '' &&
    Number.isInteger(number) &&
    number >= 0 &&
    number <= 150 &&
    reason.trim().length >= 3;
  return (
    <form
      className="grid gap-2 sm:grid-cols-[8rem_1fr_auto] sm:items-end"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        change.mutate({ id: user.id, score: number, reason: reason.trim() }, { onSuccess: onDone });
      }}
    >
      <label className="grid gap-1 text-sm font-semibold">
        {t('admin.users.newScore')}
        <input
          type="number"
          min={0}
          max={150}
          value={score}
          onChange={(e) => setScore(e.target.value)}
          className={`${INPUT} font-normal`}
        />
      </label>
      <label className="grid gap-1 text-sm font-semibold">
        {t('admin.users.reason')}
        <input
          value={reason}
          maxLength={200}
          onChange={(e) => setReason(e.target.value)}
          placeholder={t('admin.users.reasonHint')}
          className={`${INPUT} font-normal`}
        />
      </label>
      <button type="submit" disabled={!valid || change.isPending} className={SECONDARY_BUTTON}>
        {t('admin.users.save')}
      </button>
      {change.error && (
        <div className="sm:col-span-3">
          <ErrorState error={change.error} />
        </div>
      )}
    </form>
  );
}
