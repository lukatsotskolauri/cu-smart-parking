import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { isActive, useBookingBusy, useMyBookings, useScanCheckIn } from '../api/bookings';
import { useIsMockData } from '../api/health';
import { Icon } from '../components/Icon';
import { PageShell } from '../components/PageShell';
import { QrCamera } from '../components/QrCamera';
import { EmptyState, ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { PlateReader } from '../scan/PlateReader';
import { useSessionStore } from '../stores/session';

export function ScanPage() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return (
    <PageShell title={t('scan.title')}>
      {isLoggedIn ? <Tabs /> : <LoginNeeded from="/scan" text={t('scan.loginNeeded')} />}
    </PageShell>
  );
}

const TABS = [
  { key: 'qr', icon: 'scan' },
  { key: 'plate', icon: 'camera' },
] as const;

/** Check in with the booking's QR code, or with a photo of the car's plate. */
function Tabs() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<'qr' | 'plate'>('qr');
  return (
    <div className="grid gap-4">
      <div
        role="tablist"
        aria-label={t('scan.title')}
        className="flex rounded-lg border border-line p-0.5"
      >
        {TABS.map(({ key, icon }) => (
          <button
            key={key}
            id={`scan-tab-${key}`}
            type="button"
            role="tab"
            aria-selected={tab === key}
            aria-controls="scan-panel"
            onClick={() => setTab(key)}
            className={`flex h-10 flex-1 items-center justify-center gap-1.5 rounded-md px-2.5 text-sm font-semibold ${
              tab === key ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
            }`}
          >
            <Icon name={icon} className="size-4" />
            {t(`scan.tabs.${key}`)}
          </button>
        ))}
      </div>
      <div id="scan-panel" role="tabpanel" aria-labelledby={`scan-tab-${tab}`}>
        {tab === 'qr' ? (
          <Scanner />
        ) : (
          <section className="rounded-xl border border-line bg-surface-raised p-4 sm:p-6">
            <PlateReader />
          </section>
        )}
      </div>
    </div>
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
