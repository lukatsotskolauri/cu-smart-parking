import { useTranslation } from 'react-i18next';
import type { Booking } from '../api/bookings';

/** "Arrived 12 min early" and "Overstayed by 8 min"; nothing before the driver came. */
export function Punctuality({ booking }: { booking: Booking }) {
  const { t } = useTranslation();
  const { arrival, departure } = booking;
  if (!arrival && !departure) return null;
  const parts = [
    arrival && {
      key: 'arrival',
      late: arrival.verdict === 'late',
      text: t(`punctuality.arrival.${arrival.verdict}`, { minutes: Math.abs(arrival.minutes) }),
    },
    departure && {
      key: 'departure',
      late: departure.verdict === 'overstayed',
      text: t(`punctuality.departure.${departure.verdict}`, {
        minutes: Math.abs(departure.minutes),
      }),
    },
  ].filter((part) => !!part);
  return (
    <p className="flex flex-wrap gap-1.5 text-sm">
      {parts.map((part) => (
        <span
          key={part.key}
          className={`rounded-chip border px-2 py-0.5 font-semibold ${part.late ? 'border-danger text-danger' : 'border-line'}`}
        >
          {part.text}
        </span>
      ))}
    </p>
  );
}
