import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAdminBookings, type AdminBooking, type AdminOperation } from '../api/admin';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatPeriod } from '../lib/time';
import { INPUT } from './parts';

const SCOPES = ['live', 'today'] as const;

const OPERATIONS: Record<string, AdminOperation[]> = {
  booked: ['check-in', 'cancel'],
  checked_in: ['check-out'],
};

/** Bookings made in the app, with check-in, check-out and cancel on behalf of the driver. */
export function BookingTable({
  onOperation,
  isBusy,
  error,
}: {
  onOperation: (id: number, operation: AdminOperation) => void;
  isBusy: boolean;
  error: unknown;
}) {
  const { t } = useTranslation();
  const [scope, setScope] = useState<(typeof SCOPES)[number]>('live');
  const [q, setQ] = useState('');
  const bookings = useAdminBookings(scope, q.trim());

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap items-end gap-2">
        <div
          role="group"
          aria-label={t('admin.bookings.scope')}
          className="flex rounded-lg border border-line p-0.5"
        >
          {SCOPES.map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={scope === key}
              onClick={() => setScope(key)}
              className={`min-h-11 rounded-md px-3 text-sm font-semibold ${
                scope === key ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
              }`}
            >
              {t(`admin.bookings.scopes.${key}`)}
            </button>
          ))}
        </div>
        <label className="grid flex-1 gap-1 text-sm font-semibold">
          {t('admin.bookings.search')}
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t('admin.bookings.searchHint')}
            className={`${INPUT} font-normal`}
          />
        </label>
      </div>
      {error ? <ErrorState error={error} /> : null}
      {bookings.error ? (
        <ErrorState error={bookings.error} onRetry={() => void bookings.refetch()} />
      ) : !bookings.data ? (
        <LoadingState />
      ) : bookings.data.length === 0 ? (
        <EmptyState icon="bookings" text={t('admin.bookings.empty')} />
      ) : (
        <ul className="grid gap-2">
          {bookings.data.map((b) => (
            <BookingRow key={b.id} booking={b} isBusy={isBusy} onOperation={onOperation} />
          ))}
        </ul>
      )}
    </div>
  );
}

function BookingRow({
  booking,
  isBusy,
  onOperation,
}: {
  booking: AdminBooking;
  isBusy: boolean;
  onOperation: (id: number, operation: AdminOperation) => void;
}) {
  const { t } = useTranslation();
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line p-2.5">
      <div className="min-w-0">
        <p className="font-semibold break-words">
          {booking.spot_code} · {booking.user_name}
        </p>
        <p className="text-sm text-fg-muted">
          {booking.plate} · {formatPeriod(t, new Date(booking.start), new Date(booking.end))} ·{' '}
          {t(`admin.bookings.status.${booking.status}`)}
        </p>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {(OPERATIONS[booking.status] ?? []).map((op) => (
          <button
            key={op}
            type="button"
            disabled={isBusy}
            onClick={() => onOperation(booking.id, op)}
            aria-label={t(`admin.bookings.operations.${op}Label`, { spot: booking.spot_code })}
            className={`min-h-11 rounded-lg border px-3 text-sm font-semibold ${
              op === 'cancel' ? 'border-danger text-danger' : 'border-line hover:bg-surface'
            }`}
          >
            {t(`admin.bookings.operations.${op}`)}
          </button>
        ))}
      </div>
    </li>
  );
}
