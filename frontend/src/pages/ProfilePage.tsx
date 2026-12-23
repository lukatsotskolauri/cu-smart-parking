import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useMe } from '../api/auth';
import { Icon } from '../components/Icon';
import { LicensePlate } from '../components/LicensePlate';
import { PageShell } from '../components/PageShell';
import { Avatar, RoleBadges, TrustScore } from '../components/ProfileParts';
import { SignOutButton } from '../components/SignOutButton';

const SHORTCUTS = [
  { to: '/bookings', key: 'bookings' },
  { to: '/schedule', key: 'schedule' },
] as const;

export function ProfilePage() {
  const { t } = useTranslation();
  const user = useMe();
  if (!user) return null; // on the way to the login page
  return (
    <PageShell title={t('nav.profile')}>
      <section className="card flex flex-col gap-5 bg-hero-soft p-5 md:flex-row md:items-center md:justify-between">
        <div className="flex min-w-0 items-center gap-4">
          <Avatar user={user} className="size-18 text-2xl shadow-card" />
          <div className="grid min-w-0 gap-1.5">
            <h2 className="text-section font-bold">{user.full_name}</h2>
            <p className="text-sm break-words text-fg-muted">{user.email}</p>
            <RoleBadges user={user} />
          </div>
        </div>
        {user.plate_number && (
          <LicensePlate
            number={user.plate_number}
            className="w-full max-w-72 shrink-0 self-center"
          />
        )}
      </section>

      <section aria-label={t('profile.trust')} className="card grid gap-3 p-5">
        <TrustScore score={user.trust_score} />
        <p className="text-sm text-fg-muted">{t('profile.trustHint')}</p>
      </section>

      <nav aria-label={t('profile.shortcuts')} className="grid gap-3 sm:grid-cols-2">
        {SHORTCUTS.map(({ to, key }) => (
          <Link key={to} to={to} className="card card-press flex items-center gap-3 p-4 font-bold">
            <span className="grid size-11 place-items-center rounded-control bg-accent-soft text-accent-soft-fg">
              <Icon name={key} />
            </span>
            {t(`nav.${key}`)}
            <Icon name="arrow" className="ml-auto size-5 text-fg-muted" />
          </Link>
        ))}
      </nav>
      <div className="grid sm:justify-start">
        <SignOutButton />
      </div>
    </PageShell>
  );
}
