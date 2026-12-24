import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAudit, type AuditLine } from '../api/admin';
import { formatMoney } from '../api/payments';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { formatDay, formatTime } from '../lib/time';
import { INPUT } from './parts';

/** What happened to bookings, and what admins changed, newest first. */
export function AuditLog() {
  const { t } = useTranslation();
  const [bookingId, setBookingId] = useState('');
  const id = Number(bookingId);
  const audit = useAudit(Number.isInteger(id) && id > 0 ? { booking_id: id } : {});

  return (
    <div className="grid gap-3">
      <label className="grid gap-1 text-sm font-semibold sm:max-w-xs">
        {t('admin.audit.booking')}
        <input
          type="number"
          min={1}
          value={bookingId}
          onChange={(e) => setBookingId(e.target.value)}
          placeholder={t('admin.audit.bookingHint')}
          className={`${INPUT} font-normal`}
        />
      </label>
      {audit.error ? (
        <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />
      ) : !audit.data ? (
        <LoadingState shape="list" />
      ) : audit.data.length === 0 ? (
        <EmptyState art="search" text={t('admin.audit.empty')} />
      ) : (
        <ol className="stagger grid gap-2">
          {audit.data.map((line, index) => (
            <Line key={`${line.at}-${line.kind}-${index}`} line={line} />
          ))}
        </ol>
      )}
    </div>
  );
}

function Line({ line }: { line: AuditLine }) {
  const { t, i18n } = useTranslation();
  const at = new Date(line.at);
  const isAdmin = line.kind.startsWith('admin_');
  const reason = typeof line.details.reason === 'string' ? line.details.reason : null;
  const amount = typeof line.details.amount === 'string' ? line.details.amount : null;
  const change =
    line.kind === 'admin_trust'
      ? t('admin.audit.trustChange', { before: line.details.before, after: line.details.after })
      : amount
        ? formatMoney(t, amount, i18n.language)
        : null;
  return (
    <li
      className={`grid gap-0.5 rounded-control border bg-surface-raised p-3 text-sm ${isAdmin ? 'border-accent' : 'border-line'}`}
    >
      <p className="flex flex-wrap gap-x-2">
        <time dateTime={line.at} className="text-fg-muted tabular-nums">
          {formatDay(t, at)} {formatTime(at)}
        </time>
        <span className="font-semibold">{t(`admin.audit.kinds.${line.kind}`)}</span>
        {line.booking_id !== null && (
          <span className="text-fg-muted">
            {t('admin.audit.bookingNo', { id: line.booking_id })}
          </span>
        )}
      </p>
      <p className="break-words">
        {[line.user, line.spot, change].filter(Boolean).join(' · ')}
        {line.actor && (
          <span className="text-fg-muted"> · {t('admin.audit.by', { name: line.actor })}</span>
        )}
      </p>
      {reason && <p className="break-words text-fg-muted">{t('admin.audit.reason', { reason })}</p>}
    </li>
  );
}
