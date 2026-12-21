import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';

const pad = (n: number) => String(n).padStart(2, '0');

/** "Leaves in 4:05", until the announced time has passed. */
export function Countdown({ until }: { until: string }) {
  const { t } = useTranslation();
  const { now } = useVirtualClock();
  if (!now) return null;
  const seconds = Math.ceil((Date.parse(until) - now.getTime()) / 1000);
  return (
    <span data-countdown className="inline-block whitespace-nowrap tabular-nums">
      {seconds > 0
        ? t('spot.leavesIn', { time: `${Math.floor(seconds / 60)}:${pad(seconds % 60)}` })
        : t('spot.leavesNow')}
    </span>
  );
}
