import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import {
  bookingCalls,
  isSimulated,
  useBookingAction,
  useBookingBusy,
  useBookingRules,
  useQrCode,
  type Booking,
} from '../api/bookings';
import { useVirtualClock } from '../api/health';
import { formatMoney, isZero } from '../api/payments';
import { formatPeriod, formatTime } from '../lib/time';
import { STATUS_STYLE } from '../map/status';
import { SimulatedBadge } from './badges';
import { Countdown } from './Countdown';
import { Icon } from './Icon';
import { Punctuality } from './Punctuality';
import { ErrorState, LoadingState } from './States';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from './buttons';

const LEAVING_MINUTES = [5, 10, 15, 20];
const EXTEND_MINUTES = [15, 30, 60];
const MINUTE_MS = 60_000;

/** The current booking with its QR code and everything the driver can do with it. */
export function BookingCard({
  booking,
  onCheckedOut,
}: {
  booking: Booking;
  /** Opens the payment screen for what is due. */
  onCheckedOut: (booking: Booking) => void;
}) {
  const { t, i18n } = useTranslation();
  const estimate = booking.estimated_cost?.total;
  const isBooked = booking.status === 'booked';
  const badge =
    STATUS_STYLE[isBooked ? 'booked' : booking.leaving_at ? 'leaving_soon' : 'occupied'].badge;
  return (
    <article
      aria-labelledby={`booking-${booking.id}`}
      className="grid items-start gap-5 rounded-xl border border-line bg-surface-raised p-4 sm:grid-cols-[1fr_auto] sm:p-6"
    >
      <div className="grid gap-4">
        <div className="grid gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h3 id={`booking-${booking.id}`} className="text-xl font-bold">
              {t('spot.title', { code: booking.spot_code })}
            </h3>
            <span role="status" className={`rounded-md px-2 py-0.5 text-sm font-semibold ${badge}`}>
              {booking.leaving_at ? (
                <Countdown until={booking.leaving_at} />
              ) : (
                t(`bookings.status.${booking.status}`)
              )}
            </span>
            {isSimulated(booking) && <SimulatedBadge />}
          </div>
          <p className="font-semibold tabular-nums">
            {formatPeriod(t, new Date(booking.start), new Date(booking.end))}
          </p>
          {isBooked && booking.check_in_deadline && (
            <p className="text-sm text-fg-muted">
              {t('booking.checkInBy', { time: formatTime(new Date(booking.check_in_deadline)) })}
            </p>
          )}
          <Punctuality booking={booking} />
          {estimate && (
            <p className="text-sm">
              {t('money.estimate', { amount: formatMoney(t, estimate, i18n.language) })}
              {!isZero(booking.paid) &&
                ` · ${t('money.prepaid', { amount: formatMoney(t, booking.paid, i18n.language) })}`}
            </p>
          )}
        </div>
        <Actions booking={booking} onCheckedOut={onCheckedOut} />
      </div>
      <QrCode booking={booking} />
    </article>
  );
}

function Actions({
  booking,
  onCheckedOut,
}: {
  booking: Booking;
  onCheckedOut: (booking: Booking) => void;
}) {
  const { t } = useTranslation();
  const { now } = useVirtualClock();
  const { data: rules } = useBookingRules();
  const action = useBookingAction();
  const isBusy = useBookingBusy();
  const isBooked = booking.status === 'booked';

  const start = Date.parse(booking.start);
  const end = Date.parse(booking.end);
  const opensAt = rules && new Date(start - rules.check_in_early_minutes * MINUTE_MS);
  const isTooEarly = opensAt !== undefined && now !== undefined && now < opensAt;
  const isTooLong = (minutes: number) =>
    rules !== undefined && end + minutes * MINUTE_MS - start > rules.max_hours * 60 * MINUTE_MS;

  return (
    <div className="grid gap-4">
      {isBooked ? (
        <div className="grid gap-2">
          <div className="grid gap-2 min-[420px]:grid-cols-2">
            <button
              type="button"
              disabled={isBusy || isTooEarly}
              onClick={() => action.mutate(bookingCalls.checkIn(booking.id))}
              className={PRIMARY_BUTTON}
            >
              {t('bookings.checkIn')}
            </button>
            <Link to="/scan" className={SECONDARY_BUTTON}>
              <Icon name="scan" />
              {t('bookings.scan')}
            </Link>
          </div>
          {isTooEarly && (
            <p className="text-sm text-fg-muted">
              {t('bookings.opensAt', { time: formatTime(opensAt) })}
            </p>
          )}
        </div>
      ) : (
        <button
          type="button"
          disabled={isBusy}
          onClick={() =>
            action.mutate(bookingCalls.checkOut(booking.id), { onSuccess: onCheckedOut })
          }
          className={PRIMARY_BUTTON}
        >
          {t('bookings.checkOut')}
        </button>
      )}
      {!isBooked && (
        <div className="grid gap-2">
          <p id="leaving-label" className="text-sm font-semibold">
            {t('bookings.leavingSoon')}
          </p>
          <div role="group" aria-labelledby="leaving-label" className="grid grid-cols-4 gap-2">
            {LEAVING_MINUTES.map((minutes) => (
              <button
                key={minutes}
                type="button"
                disabled={isBusy}
                onClick={() => action.mutate(bookingCalls.leavingSoon(booking.id, minutes))}
                className={`${SECONDARY_BUTTON} px-1!`}
              >
                {t('bookings.inMinutes', { count: minutes })}
              </button>
            ))}
          </div>
          <p className="text-sm text-fg-muted">
            {t(booking.leaving_at ? 'bookings.leavingUndo' : 'bookings.leavingHint')}
          </p>
        </div>
      )}

      <div className="grid gap-2">
        <p id="extend-label" className="text-sm font-semibold">
          {t('bookings.extend')}
        </p>
        <div role="group" aria-labelledby="extend-label" className="grid grid-cols-3 gap-2">
          {EXTEND_MINUTES.map((minutes) => (
            <button
              key={minutes}
              type="button"
              disabled={isBusy || isTooLong(minutes)}
              onClick={() => action.mutate(bookingCalls.extend(booking.id, minutes))}
              className={`${SECONDARY_BUTTON} px-1!`}
            >
              {t('clock.minutes', { count: minutes })}
            </button>
          ))}
        </div>
        {rules && isTooLong(EXTEND_MINUTES[0]) && (
          <p className="text-sm text-fg-muted">
            {t('errors.max_duration', { hours: rules.max_hours })}
          </p>
        )}
      </div>

      {isBooked && (
        <CancelButton
          isBusy={isBusy}
          isLate={
            rules !== undefined &&
            now !== undefined &&
            start - now.getTime() < rules.free_cancel_minutes * MINUTE_MS
          }
          onCancel={() => action.mutate(bookingCalls.cancel(booking.id))}
        />
      )}
      {action.error && <ErrorState error={action.error} />}
    </div>
  );
}

interface CancelProps {
  isBusy: boolean;
  /** So late that it costs trust points. */
  isLate: boolean;
  onCancel: () => void;
}

/** Asks once more, because a cancelled spot may be gone at once. */
function CancelButton({ isBusy, isLate, onCancel }: CancelProps) {
  const { t } = useTranslation();
  const [isAsking, setIsAsking] = useState(false);
  if (!isAsking) {
    return (
      <button
        type="button"
        disabled={isBusy}
        onClick={() => setIsAsking(true)}
        className={`${SECONDARY_BUTTON} text-danger`}
      >
        {t('bookings.cancel')}
      </button>
    );
  }
  return (
    <div role="group" aria-labelledby="cancel-label" className="grid gap-2">
      <p id="cancel-label" className="text-sm font-semibold">
        {t('bookings.cancelQuestion')}
      </p>
      {isLate && <p className="text-sm">{t('bookings.lateCancel')}</p>}
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          disabled={isBusy}
          onClick={onCancel}
          className={`${SECONDARY_BUTTON} text-danger`}
        >
          {t('bookings.cancelYes')}
        </button>
        <button
          type="button"
          autoFocus
          disabled={isBusy}
          onClick={() => setIsAsking(false)}
          className={SECONDARY_BUTTON}
        >
          {t('bookings.cancelNo')}
        </button>
      </div>
    </div>
  );
}

function QrCode({ booking }: { booking: Booking }) {
  const { t } = useTranslation();
  const { data, error, refetch } = useQrCode(booking.id);
  return (
    <figure className="grid w-52 justify-items-center gap-2 justify-self-center">
      {data ? (
        <img
          src={data}
          alt={t('bookings.qrAlt', { spot: booking.spot_code })}
          className="w-full rounded-lg"
        />
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : (
        <LoadingState />
      )}
      {booking.status === 'booked' && (
        <figcaption className="text-center text-xs text-fg-muted">
          {t('bookings.qrHint')}
        </figcaption>
      )}
    </figure>
  );
}
