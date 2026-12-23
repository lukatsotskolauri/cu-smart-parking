import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import type { Booking } from '../api/bookings';
import { zoneName, type Lot, type Spot, type Zone } from '../api/parking';
import { Countdown } from '../components/Countdown';
import { Sheet } from '../components/Sheet';
import { StatusChip } from '../components/StatusChip';
import { SuccessCheck } from '../components/SuccessCheck';
import { PRIMARY_BUTTON } from '../components/buttons';
import { formatPeriod, formatTime } from '../lib/time';
import { useSessionStore } from '../stores/session';
import { BookingForm, type BookingDraft } from './BookingForm';
import { SpotChance } from './SpotChance';
import { TypeGlyph, VipMark } from './glyphs';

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

/** What is known about a spot, and the form to book it. */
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
            className="grid justify-items-center gap-2 rounded-control bg-status-free/15 p-4 text-center text-sm font-semibold"
          >
            <SuccessCheck className="size-14" />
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
    <Sheet
      titleId="spot-title"
      title={
        <h2 id="spot-title" ref={heading} tabIndex={-1} className="text-xl font-bold outline-none">
          {t('spot.title', { code: spot.code })}
        </h2>
      }
      onClose={onClose}
    >
      <dl className="mb-4 grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2 text-sm">
        <dt className="text-fg-muted">{t('spot.status')}</dt>
        <dd>
          <StatusChip status={spot.status}>{t(`status.${spot.status}`)}</StatusChip>{' '}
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
    </Sheet>
  );
}
