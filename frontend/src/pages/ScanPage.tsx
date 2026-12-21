import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { isActive, useBookingBusy, useMyBookings, useScanCheckIn } from '../api/bookings';
import { useIsMockData } from '../api/health';
import { PageShell } from '../components/PageShell';
import { QrCamera } from '../components/QrCamera';
import { EmptyState, ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { useSessionStore } from '../stores/session';

export function ScanPage() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return (
    <PageShell title={t('scan.title')}>
      {isLoggedIn ? <Scanner /> : <LoginNeeded from="/scan" text={t('scan.loginNeeded')} />}
    </PageShell>
  );
}

function Scanner() {
  const { t } = useTranslation();
  const { data: bookings, error, refetch } = useMyBookings();
  const isMock = useIsMockData();
  const checkIn = useScanCheckIn();
  const isBusy = useBookingBusy();
  const booking = bookings?.find((b) => b.status === 'booked');
  const toBookings = (
    <Link to="/bookings" className={PRIMARY_BUTTON}>
      {t('booking.showMine')}
    </Link>
  );

  // First, because the booking is no longer waiting for a check-in after a successful one.
  if (checkIn.data) {
    return (
      <EmptyState icon="bookings" text={t('scan.done', { spot: checkIn.data.spot_code })}>
        {toBookings}
      </EmptyState>
    );
  }
  if (!bookings) {
    return error ? <ErrorState error={error} onRetry={() => void refetch()} /> : <LoadingState />;
  }
  if (!booking && !checkIn.isPending) {
    if (bookings.some(isActive)) {
      return (
        <EmptyState icon="scan" text={t('scan.already')}>
          {toBookings}
        </EmptyState>
      );
    }
    return (
      <EmptyState icon="scan" text={t('scan.noBooking')}>
        <Link to="/" className={PRIMARY_BUTTON}>
          {t('bookings.findSpot')}
        </Link>
      </EmptyState>
    );
  }
  if (!booking || checkIn.isPending) {
    return (
      <p role="status" className="p-6 text-center text-fg-muted">
        {t('scan.checking')}
      </p>
    );
  }

  return (
    <section className="grid gap-4 rounded-xl border border-line bg-surface-raised p-4 sm:p-6">
      <p className="font-semibold">{t('scan.for', { spot: booking.spot_code })}</p>
      {checkIn.error ? (
        <div className="grid justify-items-start gap-3">
          <ErrorState error={checkIn.error} />
          <button type="button" onClick={() => checkIn.reset()} className={SECONDARY_BUTTON}>
            {t('scan.again')}
          </button>
        </div>
      ) : (
        <QrCamera onScan={(code) => checkIn.mutate({ bookingId: booking.id, code })} />
      )}
      {isMock && (
        <div className="grid justify-items-center gap-1 border-t border-line pt-4 text-center">
          <SimulatedBadge />
          <button
            type="button"
            disabled={isBusy}
            onClick={() => checkIn.mutate({ bookingId: booking.id })}
            className={SECONDARY_BUTTON}
          >
            {t('scan.simulate')}
          </button>
          <p className="text-xs text-fg-muted">{t('scan.simulateHint')}</p>
        </div>
      )}
    </section>
  );
}
