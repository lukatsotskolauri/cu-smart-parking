import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useMe } from '../api/auth';
import { Icon } from '../components/Icon';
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
      <section className="card flex flex-wrap items-center gap-4 bg-hero-soft p-5">
        <Avatar user={user} className="size-18 text-2xl shadow-card" />
        <div className="grid min-w-0 gap-1.5">
          <h2 className="text-section font-bold">{user.full_name}</h2>
          <RoleBadges user={user} />
        </div>
      </section>

      <div className="grid gap-4 sm:gap-5 md:grid-cols-2">
        <section aria-labelledby="profile-trust" className="card grid content-start gap-3 p-5">
          <h2 id="profile-trust" className="sr-only">
            {t('profile.trust')}
          </h2>
          <TrustScore score={user.trust_score} />
          <p className="text-sm text-fg-muted">{t('profile.trustHint')}</p>
        </section>
        <section aria-labelledby="profile-details" className="card grid content-start gap-3 p-5">
          <h2 id="profile-details" className="text-section font-bold">
            {t('profile.details')}
          </h2>
          <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm">
            <dt className="text-fg-muted">{t('profile.email')}</dt>
            <dd className="font-semibold break-words">{user.email}</dd>
            <dt className="text-fg-muted">{t('profile.plate')}</dt>
            <dd className="font-semibold">{user.plate_number}</dd>
          </dl>
        </section>
      </div>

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
