import { useTranslation } from 'react-i18next';
import type { User } from '../stores/session';
import { Icon, type IconName } from './Icon';

const ROLE_ICONS: Record<User['role'], IconName> = {
  student: 'user',
  staff: 'briefcase',
  disabled: 'accessible',
  admin: 'admin',
};

/** The initials of the driver; the name stands beside it, so it is decorative. */
export function Avatar({ user, className }: { user: User; className: string }) {
  const initials = user.full_name
    .split(' ')
    .map((part) => part[0])
    .join('');
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center rounded-full bg-hero font-bold text-hero-fg ${className}`}
    >
      {initials}
    </span>
  );
}

export function RoleBadges({ user }: { user: User }) {
  const { t } = useTranslation();
  const badge =
    'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap';
  return (
    <span className="flex flex-wrap gap-1.5">
      <span className={`${badge} bg-accent-soft text-accent-soft-fg`}>
        <Icon name={ROLE_ICONS[user.role]} className="size-3.5" />
        {t(`auth.roles.${user.role}`)}
      </span>
      {user.is_vip_member && (
        <span className={`${badge} border border-vip bg-surface-raised text-vip`}>
          <Icon name="crown" className="size-3.5" />
          {t('profile.vip')}
        </span>
      )}
    </span>
  );
}

export function TrustScore({ score }: { score: number }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-1.5 text-sm">
      <p className="flex justify-between gap-3 font-semibold">
        <span>{t('profile.trust')}</span>
        <span>{t('profile.trustValue', { value: score })}</span>
      </p>
      <div aria-hidden="true" className="h-2 overflow-hidden rounded-full bg-line">
        <div
          className="h-full rounded-full bg-accent transition-[width] duration-700 ease-soft starting:w-0!"
          style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
        />
      </div>
    </div>
  );
}
