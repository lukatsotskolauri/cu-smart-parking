import { useTranslation } from 'react-i18next';
import { formatMoney } from '../api/payments';
import type { SimMetrics as Metrics } from '../api/sim';
import { formatTime } from '../lib/time';

const percent = (share: number | null) => (share === null ? null : Math.round(share * 100));

/** The live numbers of the run: time, demand, distances, no-shows, balance and accuracy. */
export function SimMetrics({ metrics }: { metrics: Metrics }) {
  const { t, i18n } = useTranslation();
  const dash = t('sim.none');
  const tiles: { key: string; value: string }[] = [
    { key: 'bookingsPerMinute', value: metrics.bookings_per_minute.toFixed(2) },
    {
      key: 'booked',
      value: t('sim.ofRequests', { booked: metrics.booked, requests: metrics.requests }),
    },
    {
      key: 'avgDrive',
      value:
        metrics.avg_drive_m === null
          ? dash
          : t('sim.meters', { value: Math.round(metrics.avg_drive_m) }),
    },
    {
      key: 'avgWalk',
      value:
        metrics.avg_walk_m === null
          ? dash
          : t('sim.meters', { value: Math.round(metrics.avg_walk_m) }),
    },
    { key: 'noShows', value: String(metrics.no_shows) },
    {
      key: 'onTime',
      value:
        metrics.on_time === null ? dash : t('common.percent', { value: percent(metrics.on_time) }),
    },
    { key: 'noSpot', value: String(metrics.no_spot) },
    { key: 'revenue', value: formatMoney(t, metrics.revenue, i18n.language) },
    {
      key: 'balance',
      value:
        metrics.balance_score === null
          ? dash
          : t('common.percent', { value: percent(metrics.balance_score) }),
    },
    {
      key: 'accuracy',
      value:
        metrics.prediction_accuracy === null
          ? t('sim.notTrained')
          : t('common.percent', { value: percent(metrics.prediction_accuracy) }),
    },
  ];
  const now = new Date(metrics.now);

  return (
    <section aria-labelledby="sim-metrics" className="grid gap-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="sim-metrics" className="font-bold">
          {t('sim.metrics')}
        </h2>
        <span className="text-sm text-fg-muted">
          {t('sim.at', { time: formatTime(now), progress: Math.round(metrics.progress * 100) })}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={t('sim.progress')}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(metrics.progress * 100)}
        className="h-1.5 overflow-hidden rounded-full bg-surface"
      >
        <div className="h-full bg-accent" style={{ width: `${metrics.progress * 100}%` }} />
      </div>
      <dl className="grid grid-cols-2 gap-2">
        {tiles.map(({ key, value }) => (
          <div key={key} className="rounded-lg border border-line px-2.5 py-1.5">
            <dt className="text-xs text-fg-muted">{t(`sim.tiles.${key}`)}</dt>
            <dd className="font-bold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <ul aria-label={t('sim.zoneLoads')} className="grid gap-1.5">
        {metrics.zones.map((zone) => {
          const taken = (n: number) => `${zone.total ? (n / zone.total) * 100 : 0}%`;
          return (
            <li
              key={zone.code}
              className="grid grid-cols-[3rem_1fr_3rem] items-center gap-2 text-sm"
            >
              <span className="font-semibold">{zone.code}</span>
              <span
                className="flex h-3 overflow-hidden rounded-full bg-surface"
                title={t('sim.zoneTitle', { ...zone })}
              >
                <span
                  className="h-full bg-status-occupied"
                  style={{ width: taken(zone.occupied) }}
                />
                <span className="h-full bg-status-booked" style={{ width: taken(zone.booked) }} />
              </span>
              <span className="text-right tabular-nums">
                {t('common.percent', { value: Math.round(zone.load * 100) })}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
