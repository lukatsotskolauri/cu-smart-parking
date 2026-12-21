import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import { useAllSpots, useZones } from '../api/parking';
import { useHmmDay, type HmmDay } from '../api/predict';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { formatDay, formatTime, toInputValue } from '../lib/time';
import { HmmTimeline } from './HmmTimeline';
import { Select } from './Select';
import { CARD } from './fields';

const DAY_MS = 86_400_000;
const DAYS_BACK = [0, 1, 2, 3, 4, 5, 6, 7];

/** Observations in which nothing changed. */
const QUIET = new Set(['empty', 'booked', 'nothing_new']);

export function HmmSection() {
  const { t } = useTranslation();
  const { now } = useVirtualClock();
  const zones = useZones(true);
  const { zoneSpots, error: spotsError, refetch: refetchSpots } = useAllSpots(zones.data, true);
  const [zoneId, setZoneId] = useState<number | null>(null);
  const [spotId, setSpotId] = useState<number | null>(null);
  // Yesterday is complete, so it shows more than today.
  const [daysBack, setDaysBack] = useState(1);

  const zone = zoneSpots.find((z) => z.zone_id === (zoneId ?? zones.data?.[0]?.id));
  const spots = zone?.spots ?? [];
  const spot = spots.find((s) => s.id === spotId) ?? spots[0];
  const dayAt = (back: number) => now && new Date(now.getTime() - back * DAY_MS);
  const date = dayAt(daysBack);
  const { data, error, refetch, isPlaceholderData } = useHmmDay(
    spot?.id,
    date && toInputValue(date).slice(0, 10),
  );

  const loadError = zones.error ?? spotsError;
  if (loadError) {
    const retry = () => {
      void zones.refetch();
      refetchSpots();
    };
    return <ErrorState error={loadError} onRetry={retry} />;
  }
  if (!spot || !now || !zones.data) return <LoadingState />;

  return (
    <>
      <section className={CARD}>
        <div className="grid gap-3 sm:grid-cols-3">
          <Select
            label={t('spot.zone')}
            value={zone!.zone_id}
            options={zones.data.map(({ id, code }) => ({
              value: id,
              label: t('map.zone', { code }),
            }))}
            onChange={setZoneId}
          />
          <Select
            label={t('hmm.spot')}
            value={spot.id}
            options={spots.map((s) => ({ value: s.id, label: s.code }))}
            onChange={setSpotId}
          />
          <Select
            label={t('booking.date')}
            value={daysBack}
            options={DAYS_BACK.map((n) => ({ value: n, label: formatDay(t, dayAt(n)!) }))}
            onChange={setDaysBack}
          />
        </div>
        {error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : data ? (
          <div className={`grid gap-4 ${isPlaceholderData ? 'opacity-60' : ''}`}>
            <p role="status" className="text-sm">
              <AiExplanation area="uncertainty" text={data.explanation} />
            </p>
            <HmmTimeline key={`${data.spot_code} ${data.day}`} data={data} />
            <News data={data} />
          </div>
        ) : (
          <LoadingState />
        )}
      </section>
      {data && !error && (
        <section className={CARD}>
          <h2 className="text-lg font-bold">{t('hmm.matrices')}</h2>
          <Matrix
            title={t('hmm.transition')}
            rows={data.states.map((s) => t(`hmm.states.${s}`))}
            columns={data.states.map((s) => t(`hmm.states.${s}`))}
            values={data.transition}
          />
          <Matrix
            title={t('hmm.emission')}
            rows={data.symbols.map((s) => t(`hmm.symbols.${s}`))}
            columns={data.states.map((s) => t(`hmm.states.${s}`))}
            values={data.symbols.map((_, k) => data.emission.map((row) => row[k]))}
          />
          <p className="text-xs text-fg-muted">{t('hmm.matrixHint')}</p>
        </section>
      )}
    </>
  );
}

/** The observations that changed something. */
function News({ data }: { data: HmmDay }) {
  const { t } = useTranslation();
  const news = data.steps.filter((s) => !QUIET.has(s.observation));
  if (news.length === 0) return <p className="text-sm text-fg-muted">{t('hmm.noNews')}</p>;
  return (
    <div className="grid gap-1 text-sm">
      <h3 className="font-semibold">{t('hmm.news')}</h3>
      <ol className="flex flex-wrap gap-1.5">
        {news.map((step) => (
          <li key={step.at} className="rounded-md border border-line px-2 py-1 text-xs">
            <span className="font-semibold tabular-nums">{formatTime(new Date(step.at))}</span>{' '}
            {t(`hmm.symbols.${step.observation}`)}
          </li>
        ))}
      </ol>
    </div>
  );
}

interface MatrixProps {
  title: string;
  rows: string[];
  columns: string[];
  values: number[][];
}

function Matrix({ title, rows, columns, values }: MatrixProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-right text-sm tabular-nums">
        <caption className="pb-1 text-left font-semibold">{title}</caption>
        <thead className="align-bottom text-fg-muted">
          <tr>
            <td />
            {columns.map((name) => (
              <th key={name} scope="col" className="py-2 pl-3 font-semibold">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((name, i) => (
            <tr key={name} className="border-t border-line">
              <th scope="row" className="py-1.5 pr-3 text-left font-normal">
                {name}
              </th>
              {values[i].map((value, j) => (
                <td key={j} className="py-1.5 pl-3">
                  {value.toFixed(3)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
