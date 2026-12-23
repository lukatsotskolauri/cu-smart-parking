import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import {
  isActive,
  bookingCalls,
  useBookingAction,
  useBookingBusy,
  useMyBookings,
  usePayment,
  type Booking,
} from '../api/bookings';
import type { SpotStatus } from '../api/parking';
import { formatMoney, isZero } from '../api/payments';
import { BookingCard } from '../components/BookingCard';
import { Icon } from '../components/Icon';
import { PageShell } from '../components/PageShell';
import { PaymentDialog } from '../components/PaymentDialog';
import { Punctuality } from '../components/Punctuality';
import { EmptyState, ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { StatusChip } from '../components/StatusChip';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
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
          {data ? <Lists bookings={data} /> : !error && <LoadingState shape="cards" />}
        </>
      )}
    </PageShell>
  );
}

function Lists({ bookings }: { bookings: Booking[] }) {
  const { t } = useTranslation();
  const [paying, setPaying] = useState<Booking | null>(null);
  const payment = usePayment();
  const active = bookings.filter(isActive);
  const history = bookings.filter((b) => !isActive(b));
  const checkIn = useBookingAction();
  const askToPay = (booking: Booking) => {
    if (!isZero(booking.due)) setPaying(booking);
  };
  const cost = paying && (paying.final_cost ?? paying.estimated_cost);
  return (
    <>
      {paying && cost && (
        <PaymentDialog
          spotCode={paying.spot_code}
          period={formatPeriod(t, new Date(paying.start), new Date(paying.end))}
          cost={cost}
          amount={paying.due}
          onPay={async () => (await payment.mutateAsync(paying.id)).payments.at(-1)}
          onPaid={
            paying.status === 'booked'
              ? () => checkIn.mutateAsync(bookingCalls.checkIn(paying.id))
              : undefined
          }
          paidText={t('toast.checkedIn', { spot: paying.spot_code })}
          onClose={() => setPaying(null)}
        />
      )}
      <h2 className="text-section font-bold">{t('bookings.active')}</h2>
      {active.length === 0 ? (
        <EmptyState art="parking" text={t('bookings.noActive')}>
          <Link to="/" className={PRIMARY_BUTTON}>
            {t('bookings.findSpot')}
          </Link>
        </EmptyState>
      ) : (
        active.map((booking) => <BookingCard key={booking.id} booking={booking} onPay={askToPay} />)
      )}
      {active.some((booking) => booking.status === 'booked') && (
        <Link
          to="/plate"
          className="flex min-h-11 items-center gap-1.5 justify-self-start text-sm font-semibold text-accent hover:underline"
        >
          <Icon name="camera" />
          {t('scan.title')}
        </Link>
      )}
      <h2 className="mt-2 text-section font-bold">{t('bookings.history')}</h2>
      {history.length === 0 ? (
        <p className="text-fg-muted">{t('bookings.noHistory')}</p>
      ) : (
        <ul className="stagger divide-y divide-line card">
          {history.map((booking) => (
            <HistoryRow key={booking.id} booking={booking} onPay={askToPay} />
          ))}
        </ul>
      )}
    </>
  );
}

/** The color of the dot: green for a visit, red for a driver who never came, else grey. */
const HISTORY_STATUS: Partial<Record<Booking['status'], SpotStatus>> = {
  checked_out: 'free',
  no_show: 'occupied',
};

/** Shows when the car was really there; bookings without a visit show the booked time. */
function HistoryRow({ booking: b, onPay }: { booking: Booking; onPay: (b: Booking) => void }) {
  const { t, i18n } = useTranslation();
  const isBusy = useBookingBusy();
  const money = (amount: string) => formatMoney(t, amount, i18n.language);
  const refunded = b.payments.filter((p) => p.status === 'simulated_refunded');
  const from = new Date(b.checked_in_at ?? b.start);
  const to = new Date(b.checked_out_at ?? b.end);
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3">
      <span className="font-semibold">{t('spot.title', { code: b.spot_code })}</span>
      <span className="flex items-center gap-2">
        <StatusChip status={HISTORY_STATUS[b.status]}>
          {t(`bookings.status.${b.status}`)}
        </StatusChip>
      </span>
      <span className="w-full text-sm text-fg-muted tabular-nums">{formatPeriod(t, from, to)}</span>
      <span className="w-full">
        <Punctuality booking={b} />
      </span>
      {b.final_cost && (
        <span className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-sm tabular-nums">
          <span className="font-semibold">
            {t('money.cost', { amount: money(b.final_cost.total) })}
          </span>
          {!isZero(b.paid) && <span>{t('money.paid', { amount: money(b.paid) })}</span>}
          {refunded.map((p) => (
            <span key={p.id}>{t('money.refunded', { amount: money(p.amount) })}</span>
          ))}
          {!isZero(b.due) && (
            <button
              type="button"
              disabled={isBusy}
              onClick={() => onPay(b)}
              className={SECONDARY_BUTTON}
            >
              {t('money.payDue', { amount: money(b.due) })}
            </button>
          )}
        </span>
      )}
    </li>
  );
}
