import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { isActive, isSimulated, useMyBookings, type Booking } from '../api/bookings';
import { BookingCard } from '../components/BookingCard';
import { PageShell } from '../components/PageShell';
import { EmptyState, ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON } from '../components/buttons';
import { formatPeriod } from '../lib/time';
import { useSessionStore } from '../stores/session';

export function BookingsPage() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const { data, error, refetch } = useMyBookings();
  return (
    <PageShell title={t('nav.bookings')}>
      {!isLoggedIn ? (
        <LoginNeeded from="/bookings" text={t('pages.loginNeeded')} />
      ) : (
        <>
          {error && <ErrorState error={error} onRetry={() => void refetch()} />}
          {data ? <Lists bookings={data} /> : !error && <LoadingState />}
        </>
      )}
    </PageShell>
  );
}

function Lists({ bookings }: { bookings: Booking[] }) {
  const { t } = useTranslation();
  const active = bookings.filter(isActive);
  const history = bookings.filter((b) => !isActive(b));
  return (
    <>
      <h2 className="text-lg font-bold">{t('bookings.active')}</h2>
      {active.length === 0 ? (
        <EmptyState icon="bookings" text={t('bookings.noActive')}>
          <Link to="/" className={PRIMARY_BUTTON}>
            {t('bookings.findSpot')}
          </Link>
        </EmptyState>
      ) : (
        active.map((booking) => <BookingCard key={booking.id} booking={booking} />)
      )}
      <h2 className="mt-2 text-lg font-bold">{t('bookings.history')}</h2>
      {history.length === 0 ? (
        <p className="text-fg-muted">{t('bookings.noHistory')}</p>
      ) : (
        <ul className="divide-y divide-line rounded-xl border border-line bg-surface-raised">
          {history.map((booking) => (
            <HistoryRow key={booking.id} booking={booking} />
          ))}
        </ul>
      )}
    </>
  );
}

/** Shows when the car was really there; bookings without a visit show the booked time. */
function HistoryRow({ booking: b }: { booking: Booking }) {
  const { t } = useTranslation();
  const from = new Date(b.checked_in_at ?? b.start);
  const to = new Date(b.checked_out_at ?? b.end);
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3">
      <span className="font-semibold">{t('spot.title', { code: b.spot_code })}</span>
      <span className="flex items-center gap-2">
        {isSimulated(b) && <SimulatedBadge />}
        <span className="rounded-md border border-line px-2 py-0.5 text-xs font-semibold text-fg-muted">
          {t(`bookings.status.${b.status}`)}
        </span>
      </span>
      <span className="w-full text-sm text-fg-muted tabular-nums">{formatPeriod(t, from, to)}</span>
    </li>
  );
}
