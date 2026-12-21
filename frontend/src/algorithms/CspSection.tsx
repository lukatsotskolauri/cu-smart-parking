import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useCspDemo, type CspPlan, type CspRequest } from '../api/ai';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation, AreaBadge, SimulatedBadge } from '../components/badges';
import { formatTime } from '../lib/time';
import { useExplain } from '../lib/useExplain';
import { Select } from './Select';
import { CARD } from './fields';

const COUNTS = [10, 20, 40, 60];
const HOURS_AHEAD = [0, 1, 3, 5];

export function CspSection() {
  const { t } = useTranslation();
  const [count, setCount] = useState(60);
  const [hoursAhead, setHoursAhead] = useState(3);
  const { data, error, refetch } = useCspDemo(count, hoursAhead);

  return (
    <>
      <section className={CARD}>
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-fg-muted">
          <SimulatedBadge /> {t('simulated.requests')}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select
            label={t('csp.count')}
            value={count}
            options={COUNTS.map((n) => ({ value: n, label: String(n) }))}
            onChange={setCount}
          />
          <Select
            label={t('algorithms.start')}
            value={hoursAhead}
            options={HOURS_AHEAD.map((hours) => ({
              value: hours,
              label: hours ? t('algorithms.inHours', { hours }) : t('algorithms.now'),
            }))}
            onChange={setHoursAhead}
          />
        </div>
        {error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : !data ? (
          <LoadingState />
        ) : (
          <>
            <p role="status" className="text-sm">
              <AiExplanation area="optimization" text={data.plan.explanation} />
            </p>
            <LoadBars plan={data.plan} />
            <p className="text-xs text-fg-muted">
              {t('csp.effort', { nodes: data.plan.nodes, backtracks: data.plan.backtracks })}{' '}
              {!data.plan.is_proven && t('csp.notProven')}
            </p>
          </>
        )}
      </section>
      {data && !error && (
        <section className={CARD}>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold">{t('csp.assignments')}</h2>
            <AreaBadge area="optimization" />
            <SimulatedBadge />
          </div>
          <Assignments requests={data.requests} plan={data.plan} />
        </section>
      )}
    </>
  );
}

const percent = (share: number) => `${Math.round(share * 100)}%`;

const BARS = [
  { key: 'before', className: 'bg-fg-muted' },
  { key: 'after', className: 'bg-accent' },
] as const;

function LoadBars({ plan }: { plan: CspPlan }) {
  const { t } = useTranslation();
  return (
    <figure className="grid gap-3">
      <ul className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
        {plan.zones.map((zone) => (
          <li key={zone.zone} data-zone={zone.zone} className="grid gap-1 text-sm">
            <p className="flex justify-between gap-2">
              <span className="font-semibold">{t('map.zone', { code: zone.zone })}</span>
              <span className="tabular-nums">
                {percent(zone.before)} → <strong>{percent(zone.after)}</strong>
              </span>
            </p>
            <div aria-hidden="true" className="relative grid gap-0.5">
              {BARS.map(({ key, className }) => (
                <div key={key} className="h-2.5 overflow-hidden rounded-sm bg-map-zone">
                  <div className={`h-full ${className}`} style={{ width: percent(zone[key]) }} />
                </div>
              ))}
              <div
                className="absolute -inset-y-1 border-l-2 border-dashed border-fg"
                style={{ left: percent(plan.load_limit) }}
              />
            </div>
          </li>
        ))}
      </ul>
      <figcaption className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-muted">
        {BARS.map(({ key, className }) => (
          <span key={key} className="flex items-center gap-1.5">
            <span className={`h-2.5 w-4 rounded-sm ${className}`} />
            {t(`csp.${key}`)}
          </span>
        ))}
        <span className="flex items-center gap-1.5">
          <span className="h-3 border-l-2 border-dashed border-fg" />
          {t('csp.limit', { value: Math.round(plan.load_limit * 100) })}
        </span>
        <span>{t('csp.loadHint')}</span>
      </figcaption>
    </figure>
  );
}

const COLUMNS = ['request', 'role', 'trust', 'time', 'wish', 'spot', 'reason'];

function Assignments({ requests, plan }: { requests: CspRequest[]; plan: CspPlan }) {
  const { t } = useTranslation();
  const explain = useExplain();
  // Highest trust first: the order in which drivers choose in contested zones.
  const rows = requests
    .map((request, index) => ({ request, result: plan.assignments[index] }))
    .sort((a, b) => b.request.trust_score - a.request.trust_score);
  return (
    <div className="max-h-96 overflow-auto" tabIndex={0}>
      <table className="w-full text-left text-sm tabular-nums">
        <thead className="sticky top-0 bg-surface-raised whitespace-nowrap text-fg-muted">
          <tr>
            {COLUMNS.map((key) => (
              <th key={key} scope="col" className="py-2 pr-4 font-semibold">
                {t(`csp.columns.${key}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ request, result }) => (
            <tr key={request.id} className="border-t border-line">
              <th scope="row" className="py-2 pr-4 font-semibold">
                {request.id}
              </th>
              <td className="py-2 pr-4 whitespace-nowrap">{t(`auth.roles.${request.role}`)}</td>
              <td className="py-2 pr-4">{request.trust_score}</td>
              <td className="py-2 pr-4 whitespace-nowrap">
                {formatTime(new Date(request.start))}–{formatTime(new Date(request.end))}
              </td>
              <td className="py-2 pr-4">{request.preferred_zone ?? '–'}</td>
              <td className="py-2 pr-4 font-semibold whitespace-nowrap">
                {result.spot_code ?? t('csp.waiting')}
              </td>
              <td className="min-w-56 py-2">{explain(result.explanation)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
