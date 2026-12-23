import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import {
  bookingCalls,
  useAlternative,
  useBookingAction,
  useBookingBusy,
  useBookingRules,
  type Booking,
  type BookingRequest,
  type BookingRules,
} from '../api/bookings';
import { ApiError, errorText } from '../api/client';
import { useVirtualClock } from '../api/health';
import type { Spot } from '../api/parking';
import { formatMoney, useQuote } from '../api/payments';
import { CostBreakdown } from '../components/CostBreakdown';
import { PaymentDialog } from '../components/PaymentDialog';
import { ProofView } from '../components/ProofView';
import { ErrorState, LoadingState } from '../components/States';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { formatPeriod, fromInputValue, toInputValue } from '../lib/time';
import { useSessionStore } from '../stores/session';

const QUICK_HOURS = [1, 2, 3, 4, 6];
const MIN_HOURS = 0.5;
const HOUR_MS = 3_600_000;
const INPUT =
  'h-11 w-full min-w-0 rounded-control border border-line bg-surface px-2.5 text-base tabular-nums md:text-sm aria-invalid:border-danger';

interface Fields {
  /** "2026-12-18" and "09:45" in Tbilisi time; null = now, following the clock. */
  start: { date: string; time: string } | null;
  hours: string;
}

const splitDate = (date: Date) => {
  const [day, time] = toInputValue(date).split(' ');
  return { date: day, time };
};

interface Problem {
  field: 'start' | 'hours';
  key: string;
  params?: Record<string, unknown>;
}

type Checked =
  | { period: { start: string; end: string }; problem?: undefined }
  | { problem: Problem; period?: undefined };

/** The same rules as on the server, which has the final word. */
function check({ start: chosen, hours: text }: Fields, now: Date, rules: BookingRules): Checked {
  let start = now;
  if (chosen) {
    const iso = fromInputValue(`${chosen.date} ${chosen.time}`);
    if (!iso) return { problem: { field: 'start', key: 'booking.invalidStart' } };
    const typed = new Date(iso);
    // The inputs have no seconds: the current minute means "now".
    if (toInputValue(typed) !== toInputValue(now)) start = typed;
    if (start.getTime() < now.getTime() - rules.start_tolerance_minutes * 60_000) {
      return { problem: { field: 'start', key: 'errors.start_in_past' } };
    }
  }
  const hours = Number(text);
  if (!(hours >= MIN_HOURS)) {
    const params = { hours: MIN_HOURS };
    return { problem: { field: 'hours', key: 'booking.minDuration', params } };
  }
  if (hours > rules.max_hours) {
    const params = { hours: rules.max_hours };
    return { problem: { field: 'hours', key: 'errors.max_duration', params } };
  }
  const end = new Date(start.getTime() + hours * HOUR_MS);
  return { period: { start: start.toISOString(), end: end.toISOString() } };
}

/** A period to start from, such as a typed request. */
export interface BookingDraft {
  start: Date;
  hours: number;
}

interface Props {
  spot: Spot;
  onBooked: (booking: Booking) => void;
  initial?: BookingDraft | null;
}

export function BookingForm({ spot, onBooked, initial }: Props) {
  const { t, i18n } = useTranslation();
  const { now, getNow } = useVirtualClock();
  const rules = useBookingRules();
  const user = useSessionStore((s) => s.user);
  const [fields, setFields] = useState<Fields>(() =>
    initial
      ? { start: splitDate(initial.start), hours: String(initial.hours) }
      : { start: null, hours: '2' },
  );
  const [request, setRequest] = useState<BookingRequest | null>(null);
  const [wantsPrepay, setWantsPrepay] = useState(false);
  /** The request waiting on the payment screen, and the booking once it is paid. */
  const [paying, setPaying] = useState<BookingRequest | null>(null);
  const [paidBooking, setPaidBooking] = useState<Booking | null>(null);
  const booking = useBookingAction();
  const isBusy = useBookingBusy();
  // The knowledge base decides on the server; this only explains the form in advance.
  const needsPrepay = spot.type === 'vip' && !user?.is_vip_member && user?.role !== 'staff';
  const prepay = needsPrepay || wantsPrepay;
  const checked = rules.data && now ? check(fields, now, rules.data) : null;
  const quote = useQuote(checked?.period ? { spot_id: spot.id, ...checked.period } : null);

  if (rules.error) return <ErrorState error={rules.error} onRetry={() => void rules.refetch()} />;
  if (!rules.data || !now || !checked) return <LoadingState />;
  const limits = rules.data;

  const { problem } = checked;
  const shown = fields.start ?? splitDate(now);
  const errorKey = booking.error instanceof ApiError ? booking.error.key : null;
  const isTaken = errorKey === 'errors.spot_taken';

  const edit = (change: Partial<Fields>) => {
    setFields({ ...fields, ...change });
    booking.reset(); // the message was about the old values
  };
  const book = (spotId: number) => {
    const { period } = check(fields, getNow(), limits);
    if (!period || isBusy) return;
    setRequest({ spot_id: spot.id, ...period });
    // An alternative is never a VIP spot of somebody else, so it needs no payment screen.
    if (prepay && spotId === spot.id) {
      setPaying({ spot_id: spotId, ...period, prepay: true });
      return;
    }
    booking.mutate(bookingCalls.create({ spot_id: spotId, ...period }), { onSuccess: onBooked });
  };
  const closePayment = () => {
    setPaying(null);
    if (paidBooking) onBooked(paidBooking);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    book(spot.id);
  };
  const invalid = (field: Problem['field']) =>
    problem?.field === field
      ? { 'aria-invalid': true, 'aria-describedby': 'booking-problem' }
      : undefined;

  return (
    <>
      <form onSubmit={submit} noValidate className="grid gap-3">
        {spot.status !== 'free' && !booking.error && (
          <p className="text-sm text-fg-muted">{t('booking.notFreeNow')}</p>
        )}
        <fieldset disabled={isBusy} className="grid grid-cols-2 gap-2 text-sm">
          <label className="grid min-w-0 gap-1">
            {t('booking.date')}
            <input
              type="date"
              required
              value={shown.date}
              min={splitDate(now).date}
              onChange={(e) => edit({ start: { ...shown, date: e.target.value } })}
              className={INPUT}
              {...invalid('start')}
            />
          </label>
          <label className="grid min-w-0 gap-1">
            {t('booking.startTime')}
            <input
              type="time"
              required
              value={shown.time}
              onChange={(e) => edit({ start: { ...shown, time: e.target.value } })}
              className={INPUT}
              {...invalid('start')}
            />
          </label>
          {fields.start && (
            <button
              type="button"
              onClick={() => edit({ start: null })}
              className="col-span-2 min-h-11 justify-self-start font-semibold text-accent underline"
            >
              {t('booking.startNow')}
            </button>
          )}
          <label htmlFor="booking-hours" className="col-span-2">
            {t('booking.duration')}
          </label>
          <div className="col-span-2 flex gap-1.5">
            <input
              id="booking-hours"
              type="number"
              inputMode="decimal"
              required
              min={MIN_HOURS}
              max={limits.max_hours}
              step={0.5}
              value={fields.hours}
              onChange={(e) => edit({ hours: e.target.value })}
              className={`${INPUT} flex-[1.6]`}
              {...invalid('hours')}
            />
            {QUICK_HOURS.filter((h) => h <= limits.max_hours).map((h) => (
              <button
                key={h}
                type="button"
                aria-label={t('booking.hours', { count: h })}
                aria-pressed={Number(fields.hours) === h}
                onClick={() => edit({ hours: String(h) })}
                className="h-11 min-w-0 flex-1 rounded-control border border-line font-semibold aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-accent-fg"
              >
                {h}
              </button>
            ))}
          </div>
        </fieldset>
        {problem && (
          <p id="booking-problem" role="alert" className="text-sm font-semibold text-danger">
            {t(problem.key, problem.params ?? {})}
          </p>
        )}
        {!problem && quote.data && (
          <details className="rounded-control border border-line px-3 py-2 text-sm">
            <summary className="min-h-8 cursor-pointer content-center font-semibold">
              <span role="status">
                {t('money.estimate', {
                  amount: formatMoney(t, quote.data.cost.total, i18n.language),
                })}
              </span>
            </summary>
            <div className="pt-2">
              <CostBreakdown cost={quote.data.cost} />
            </div>
          </details>
        )}
        {quote.error && <ErrorState error={quote.error} />}
        {needsPrepay ? (
          <p className="rounded-control border border-vip px-3 py-2 text-sm">
            {t('booking.vipPrepay')}
          </p>
        ) : (
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={wantsPrepay}
              disabled={isBusy}
              onChange={(e) => setWantsPrepay(e.target.checked)}
              className="size-5 accent-accent"
            />
            {t('booking.prepay')}
          </label>
        )}
        {isTaken && <Taken request={request} isBusy={isBusy} onBook={book} />}
        {booking.error && !isTaken && (
          <div className="grid gap-1 text-sm">
            <ErrorState error={booking.error} />
            {booking.error instanceof ApiError && booking.error.decision && (
              <ProofView proof={booking.error.decision.proof} />
            )}
            {errorKey === 'errors.active_booking_exists' && (
              <Link to="/bookings" className="font-semibold text-accent underline">
                {t('booking.showMine')}
              </Link>
            )}
          </div>
        )}
        <button
          type="submit"
          disabled={isBusy || problem !== undefined || (prepay && !quote.data)}
          className={isTaken ? SECONDARY_BUTTON : PRIMARY_BUTTON}
        >
          {t(
            booking.isPending
              ? 'booking.sending'
              : isTaken
                ? 'booking.tryAgain'
                : prepay
                  ? 'booking.payAndBook'
                  : 'booking.book',
          )}
        </button>
      </form>
      {/* Outside of the form: the payment screen has a form of its own. */}
      {paying && quote.data && (
        <PaymentDialog
          spotCode={spot.code}
          period={formatPeriod(t, new Date(paying.start), new Date(paying.end))}
          cost={quote.data.cost}
          amount={quote.data.cost.total}
          onPay={async () => {
            const made = await booking.mutateAsync(bookingCalls.create(paying));
            setPaidBooking(made);
            return made.payments.at(-1);
          }}
          onClose={closePayment}
        />
      )}
    </>
  );
}

interface TakenProps {
  request: BookingRequest | null;
  isBusy: boolean;
  onBook: (spotId: number) => void;
}

/** Somebody was faster: offer the nearest spot that is free for the same time. */
function Taken({ request, isBusy, onBook }: TakenProps) {
  const { t, i18n } = useTranslation();
  const { data, error, isFetching } = useAlternative(request);
  const isNoneFree = error instanceof ApiError && error.key === 'errors.no_free_spot';
  return (
    <section className="grid gap-2 rounded-control border border-line bg-surface p-3 text-sm">
      <p role="alert" className="font-bold">
        {t('booking.justBooked')}
      </p>
      {data && !error ? (
        <>
          <p>{i18n.language === 'ka' ? data.explanation.ka : data.explanation.en}</p>
          <button
            type="button"
            disabled={isBusy || isFetching}
            onClick={() => onBook(data.spot_id)}
            className={PRIMARY_BUTTON}
          >
            {t('booking.bookInstead', { spot: data.spot_code })}
          </button>
        </>
      ) : isFetching ? (
        <p role="status" className="text-fg-muted">
          {t('booking.searching')}
        </p>
      ) : (
        <p className={isNoneFree ? '' : 'text-danger'}>{errorText(t, error)}</p>
      )}
    </section>
  );
}
