import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { toBookingCall, type Recommendation } from '../api/agent';
import { useBookingAction, useBookingBusy } from '../api/bookings';
import { useVirtualClock } from '../api/health';
import { chancePercent, useSpotChance } from '../api/predict';
import { formatMoney, isZero } from '../api/payments';
import { useExplain } from '../lib/useExplain';
import { formatPeriod, nextQuarter } from '../lib/time';
import { ConfidenceRing } from './ConfidenceRing';
import { ErrorState } from './States';
import { AreaBadge } from './badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from './buttons';

interface Props {
  item: Recommendation;
  /** After the tap worked, with the message to show; the item itself then goes away. */
  onDone: (message: string) => void;
  /** On the map: the reasons fold away, so the map keeps its space. */
  compact?: boolean;
}

/** The predictions look three hours ahead. */
const MAX_AHEAD_MS = 3 * 3_600_000;

/** The chance that the recommended spot is free on arrival; null if that is not the question. */
function useConfidence(item: Recommendation | null): number | null {
  const { now } = useVirtualClock();
  const isSpot = item?.kind === 'book' || item?.kind === 'park_now';
  const start = isSpot && item.start && now ? new Date(item.start) : null;
  const at = start && now && (start > now ? start : nextQuarter(now));
  const isNear = at && now && at.getTime() - now.getTime() < MAX_AHEAD_MS;
  const { data } = useSpotChance(
    item?.spot_id ?? 0,
    'free',
    isNear && item?.spot_id ? at.toISOString() : undefined,
  );
  return data?.probability ? chancePercent(data.probability) : null;
}

/** One piece of advice of the assistant: what, why, at what price, and which algorithms. */
export function AgentRecommendation({ item, onDone, compact = false }: Props) {
  const { t, i18n } = useTranslation();
  const explain = useExplain();
  const action = useBookingAction();
  const isBusy = useBookingBusy();
  const call = item.action && toBookingCall(item.action);

  const confidence = useConfidence(compact ? item : null);

  const why = <p className="text-sm">{explain(item.explanation)}</p>;
  const label = t(`agent.actions.${item.kind}`, { spot: item.spot_code });
  return (
    <article
      className={`grid gap-2 rounded-control border border-line p-3 ${
        compact
          ? 'bg-surface-raised/85 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start sm:gap-x-4'
          : 'bg-surface-raised'
      }`}
    >
      <div className="grid min-w-0 gap-1">
        <div className="flex items-center gap-3">
          {confidence !== null && (
            <ConfidenceRing
              percent={confidence}
              label={t('agent.confidence', { percent: confidence })}
            />
          )}
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <h3 className="font-bold">{explain(item.title)}</h3>
              {!isZero(item.price) && (
                <p className="text-sm font-bold text-accent-soft-fg">
                  <span className="sr-only">{t('agent.price')}: </span>
                  {formatMoney(t, item.price, i18n.language)}
                </p>
              )}
            </div>
            {item.start && item.end && (
              <p className="text-sm text-fg-muted">
                {formatPeriod(t, new Date(item.start), new Date(item.end))}
              </p>
            )}
          </div>
        </div>
        {!compact && why}
        {(compact || item.contributions.length > 0) && (
          <details className="text-sm">
            <summary className="cursor-pointer py-1 font-semibold text-accent">
              {t('agent.how', { count: item.contributions.length })}
            </summary>
            <div className="mt-1 grid gap-1.5">
              {compact && why}
              <ul className="grid gap-1.5">
                {item.contributions.map((c) => (
                  <li key={c.method} data-method={c.method}>
                    <AreaBadge area={c.area} /> {explain(c.finding)}
                  </li>
                ))}
              </ul>
            </div>
          </details>
        )}
      </div>
      <div className="grid gap-2">
        {item.action?.method === 'GET' && (
          <Link to={item.action.url} className={`${PRIMARY_BUTTON} sm:justify-self-start`}>
            {label}
          </Link>
        )}
        {call && (
          <button
            type="button"
            disabled={isBusy}
            onClick={
              () =>
                void action
                  .mutateAsync(call)
                  .then(() =>
                    onDone(
                      t(item.kind === 'release' ? 'agent.released' : 'agent.booked', {
                        spot: item.spot_code,
                      }),
                    ),
                  )
                  .catch(() => undefined) // shown below
            }
            className={`${item.kind === 'release' ? SECONDARY_BUTTON : PRIMARY_BUTTON} sm:justify-self-start`}
          >
            {label}
          </button>
        )}
        {action.error && <ErrorState error={action.error} />}
      </div>
    </article>
  );
}
