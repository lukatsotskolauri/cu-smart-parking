import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import type { Spot } from '../api/parking';
import { useSpotChance } from '../api/predict';
import { AiExplanation } from '../components/badges';
import { formatTime } from '../lib/time';

const MINUTE_MS = 60_000;
const QUARTER_MS = 15 * MINUTE_MS;

/** The next quarter of an hour that is at least five minutes away: at 09:45 this is 10:00. */
const nextQuarter = (now: Date) =>
  new Date(Math.ceil((now.getTime() + 5 * MINUTE_MS) / QUARTER_MS) * QUARTER_MS);

/** "85% chance it will be free for you at 10:00", and why. */
export function SpotChance({ spot }: { spot: Spot }) {
  const { t } = useTranslation();
  const { now } = useVirtualClock();
  const { data, error } = useSpotChance(
    spot.id,
    spot.status,
    now && nextQuarter(now).toISOString(),
  );
  if (error) return null; // an extra, so the rest works without it
  if (!data) return <p className="text-sm text-fg-muted">{t('chance.loading')}</p>;
  // Zero means that this driver may not use the spot at all. No other forecast is ever certain.
  const percent = Math.min(99, Math.max(1, Math.round(data.probability * 100)));
  return (
    <section
      data-chance
      aria-label={t('chance.label')}
      className="grid gap-1 rounded-lg border border-line bg-surface p-3 text-sm"
    >
      {data.probability > 0 && (
        <>
          <p className="font-semibold">
            {t('chance.text', { percent, time: formatTime(new Date(data.at)) })}
          </p>
          <div aria-hidden="true" className="h-1.5 overflow-hidden rounded-full bg-line">
            <div className="h-full bg-accent" style={{ width: `${percent}%` }} />
          </div>
        </>
      )}
      <p className="text-fg-muted">
        <AiExplanation area="uncertainty" text={data.explanation} />
      </p>
    </section>
  );
}
