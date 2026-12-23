import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import type { Spot } from '../api/parking';
import { chancePercent, useSpotChance } from '../api/predict';
import { AiExplanation } from '../components/badges';
import { formatTime, nextQuarter } from '../lib/time';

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
  if (!data) {
    return (
      <div className="grid gap-2 rounded-control bg-surface p-3">
        <p className="text-sm text-fg-muted">{t('chance.loading')}</p>
        <div className="skeleton h-1.5" />
      </div>
    );
  }
  const percent = chancePercent(data.probability);
  return (
    <section
      data-chance
      aria-label={t('chance.label')}
      className="grid gap-1.5 rounded-control bg-surface p-3 text-sm"
    >
      {percent > 0 && (
        <>
          <p className="font-semibold">
            {t('chance.text', { percent, time: formatTime(new Date(data.at)) })}
          </p>
          <div aria-hidden="true" className="h-2 overflow-hidden rounded-full bg-line">
            <div
              className="h-full rounded-full bg-accent transition-[width] duration-700 ease-soft starting:w-0!"
              style={{ width: `${percent}%` }}
            />
          </div>
        </>
      )}
      <p className="text-fg-muted">
        <AiExplanation area="uncertainty" text={data.explanation} />
      </p>
    </section>
  );
}
