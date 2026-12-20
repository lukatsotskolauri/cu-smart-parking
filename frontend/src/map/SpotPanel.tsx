import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { errorText } from '../api/client';
import { useVirtualClock } from '../api/health';
import { useBookSpot, zoneName, type Spot, type Zone } from '../api/parking';
import { Icon } from '../components/Icon';
import { formatTime } from '../lib/time';
import { useSessionStore } from '../stores/session';
import { StatusGlyph, TypeGlyph } from './glyphs';
import { STATUS_STYLE } from './status';

const DURATIONS = [1, 2, 3, 4, 6];
const PRIMARY =
  'flex h-12 items-center justify-center rounded-xl bg-accent font-bold text-accent-fg';

interface Props {
  spot: Spot;
  zone: Zone;
  onClose: () => void;
}

/** Bottom sheet on phones, card on the right on larger screens. */
export function SpotPanel({ spot, zone, onClose }: Props) {
  const { t, i18n } = useTranslation();
  const { getNow } = useVirtualClock();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const [hours, setHours] = useState(2);
  const booking = useBookSpot();
  const heading = useRef<HTMLHeadingElement>(null);

  // Tell screen readers and keyboard users that the panel opened.
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);

  const book = () => {
    const start = getNow();
    const end = new Date(start.getTime() + hours * 3_600_000);
    booking.mutate({ spot_id: spot.id, start: start.toISOString(), end: end.toISOString() });
  };

  const action = () => {
    if (booking.data) {
      const time = formatTime(new Date(booking.data.end));
      return (
        <p
          role="status"
          className={`rounded-lg px-3 py-2 text-sm font-semibold ${STATUS_STYLE.free.badge}`}
        >
          {t('spot.booked', { time })}
        </p>
      );
    }
    if (spot.status !== 'free') {
      return <p className="text-sm text-fg-muted">{t('spot.notFree')}</p>;
    }
    if (!isLoggedIn) {
      return (
        <Link to="/login" className={PRIMARY}>
          {t('spot.loginToBook')}
        </Link>
      );
    }
    return (
      <div className="grid gap-2">
        <p className="text-sm">{t('spot.duration')}</p>
        <div role="group" aria-label={t('spot.duration')} className="grid grid-cols-5 gap-1.5">
          {DURATIONS.map((h) => (
            <button
              key={h}
              type="button"
              aria-pressed={hours === h}
              onClick={() => setHours(h)}
              className={`h-10 rounded-lg border text-sm font-semibold ${
                hours === h ? 'border-accent bg-accent text-accent-fg' : 'border-line'
              }`}
            >
              {t('spot.hours', { count: h })}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={book}
          disabled={booking.isPending}
          className={`${PRIMARY} disabled:opacity-60`}
        >
          {t(booking.isPending ? 'spot.booking' : 'spot.book')}
        </button>
      </div>
    );
  };

  return (
    <aside
      aria-labelledby="spot-title"
      onKeyDown={(e) => e.key === 'Escape' && onClose()}
      className="absolute inset-x-0 bottom-0 z-10 max-h-full overflow-y-auto rounded-t-2xl border border-line bg-surface-raised p-4 shadow-2xl md:inset-x-auto md:right-3 md:bottom-3 md:w-80 md:rounded-2xl"
    >
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id="spot-title" ref={heading} tabIndex={-1} className="text-xl font-bold outline-none">
          {t('spot.title', { code: spot.code })}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t('common.close')}
          className="-m-1 flex size-10 items-center justify-center rounded-lg hover:bg-surface"
        >
          <Icon name="close" />
        </button>
      </div>
      <dl className="mb-4 grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2 text-sm">
        <dt className="text-fg-muted">{t('spot.status')}</dt>
        <dd>
          <span
            className={`inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 font-semibold ${STATUS_STYLE[spot.status].badge}`}
          >
            <StatusGlyph status={spot.status} size="1.1em" />
            {t(`status.${spot.status}`)}
          </span>
        </dd>
        <dt className="text-fg-muted">{t('spot.type')}</dt>
        <dd className="flex items-center gap-1.5 font-semibold">
          <TypeGlyph type={spot.type} size="1.2em" />
          {t(`spot.types.${spot.type}`)}
        </dd>
        <dt className="text-fg-muted">{t('spot.zone')}</dt>
        <dd className="font-semibold">
          {zone.code}, {zoneName(zone, i18n.language)}
        </dd>
      </dl>
      {action()}
      {booking.error && (
        <p role="alert" className="mt-2 text-sm font-semibold text-danger">
          {errorText(t, booking.error)}
        </p>
      )}
    </aside>
  );
}
