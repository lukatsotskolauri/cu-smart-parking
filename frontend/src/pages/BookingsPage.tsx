import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ComingSoon } from '../components/ComingSoon';
import { PageShell } from '../components/PageShell';
import { useSessionStore } from '../stores/session';

export function BookingsPage() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return (
    <PageShell title={t('nav.bookings')}>
      {isLoggedIn ? (
        <ComingSoon icon="bookings" text={t('pages.bookings')} />
      ) : (
        <section className="grid justify-items-center gap-4 rounded-xl border border-line bg-surface-raised px-4 py-12 text-center">
          <p>{t('pages.loginNeeded')}</p>
          <Link
            to="/login"
            state={{ from: '/bookings' }}
            className="flex h-11 items-center rounded-lg bg-accent px-5 font-bold text-accent-fg"
          >
            {t('auth.login')}
          </Link>
        </section>
      )}
    </PageShell>
  );
}
