import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { Booking } from '../api/bookings';
import { zoneName, type Lot, type Spot, type Zone } from '../api/parking';
import { Countdown } from '../components/Countdown';
import { Icon } from '../components/Icon';
import { PRIMARY_BUTTON } from '../components/buttons';
import { formatPeriod, formatTime } from '../lib/time';
import { useSessionStore } from '../stores/session';
import { BookingForm, type BookingDraft } from './BookingForm';
import { SpotChance } from './SpotChance';
import { StatusGlyph, TypeGlyph, VipMark } from './glyphs';
import { STATUS_STYLE } from './status';

interface Props {
  spot: Spot;
  zone: Zone;
  lot: Lot | null;
  /** The booking just made for this spot. */
  confirmed: Booking | null;
  onBooked: (booking: Booking) => void;
  onClose: () => void;
  /** Fills in the form, for a typed request. */
  draft?: BookingDraft | null;
}

/** Bottom sheet on phones, card on the right on larger screens. */
export function SpotPanel({ spot, zone, lot, confirmed, onBooked, onClose, draft }: Props) {
  const { t, i18n } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const heading = useRef<HTMLHeadingElement>(null);

  // Tell screen readers and keyboard users that the panel opened.
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);

  const action = () => {
    if (confirmed) {
      const period = formatPeriod(t, new Date(confirmed.start), new Date(confirmed.end));
      const deadline = confirmed.check_in_deadline;
      return (
        <div className="grid gap-3">
          <div
            role="status"
            className={`rounded-lg px-3 py-2 text-sm font-semibold ${STATUS_STYLE.free.badge}`}
          >
            <p>{t('booking.done', { period })}</p>
            {deadline && <p>{t('booking.checkInBy', { time: formatTime(new Date(deadline)) })}</p>}
          </div>
          <Link to="/bookings" className={PRIMARY_BUTTON}>
            {t('booking.showMine')}
          </Link>
        </div>
      );
    }
    if (!isLoggedIn) {
      return (
        <Link to="/login" className={PRIMARY_BUTTON}>
          {t('spot.loginToBook')}
        </Link>
      );
    }
    return <BookingForm spot={spot} onBooked={onBooked} initial={draft} />;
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
          </span>{' '}
          {spot.leaving_at && <Countdown until={spot.leaving_at} />}
        </dd>
        <dt className="text-fg-muted">{t('spot.type')}</dt>
        <dd className="flex items-center gap-1.5 font-semibold">
          {spot.type === 'vip' ? (
            <VipMark size="1.2em" />
          ) : (
            <TypeGlyph type={spot.type} size="1.2em" />
          )}
          {t(`spot.types.${spot.type}`)}
        </dd>
        {lot && (
          <>
            <dt className="text-fg-muted">{t('spot.lot')}</dt>
            <dd className="font-semibold">{zoneName(lot, i18n.language)}</dd>
          </>
        )}
        <dt className="text-fg-muted">{t('spot.zone')}</dt>
        <dd className="font-semibold">
          {zone.code}, {zoneName(zone, i18n.language)}
        </dd>
        <dt className="text-fg-muted">{t('spot.walk')}</dt>
        <dd className="font-semibold">{t('map.walk', { value: Math.round(spot.walk_m) })}</dd>
      </dl>
      <div className="grid gap-4">
        <SpotChance spot={spot} />
        {action()}
      </div>
    </aside>
  );
}
