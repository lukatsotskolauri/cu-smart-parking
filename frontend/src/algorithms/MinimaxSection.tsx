import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useZoneAdvice, type ZoneAdvice, type ZoneQuestion } from '../api/ai';
import { useZones } from '../api/parking';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { GameTree } from './GameTree';
import { Select } from './Select';
import { CARD } from './fields';

const DEPTHS = [2, 3, 4];
const RIVALS = [null, 5, 10, 20];

export function MinimaxSection() {
  const { t } = useTranslation();
  const zones = useZones(true).data ?? [];
  const [question, setQuestion] = useState<ZoneQuestion>({
    preferred_zone: null,
    depth: 3,
    rivals_per_turn: null,
  });
  const { data, error, refetch } = useZoneAdvice(question);
  const edit = (change: Partial<ZoneQuestion>) => setQuestion({ ...question, ...change });

  return (
    <>
      <section className={CARD}>
        <div className="grid gap-3 sm:grid-cols-3">
          <Select
            label={t('minimax.wish')}
            value={question.preferred_zone}
            options={[
              { value: null, label: t('search.anyZone') },
              ...zones.map(({ code }) => ({ value: code, label: t('map.zone', { code }) })),
            ]}
            onChange={(preferred_zone) => edit({ preferred_zone })}
          />
          <Select
            label={t('minimax.rivals')}
            value={question.rivals_per_turn}
            options={RIVALS.map((n) => ({
              value: n,
              label: n === null ? t('minimax.observed') : t('minimax.cars', { count: n }),
            }))}
            onChange={(rivals_per_turn) => edit({ rivals_per_turn })}
          />
          <Select
            label={t('minimax.depth')}
            value={question.depth}
            options={DEPTHS.map((n) => ({ value: n, label: String(n) }))}
            onChange={(depth) => edit({ depth })}
          />
        </div>
        {error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : data ? (
          <Advice advice={data} />
        ) : (
          <LoadingState />
        )}
      </section>
      {data && !error && (
        <section className={CARD}>
          <h2 className="text-lg font-bold">{t('minimax.tree')}</h2>
          <GameTree tree={data.tree} />
        </section>
      )}
    </>
  );
}

function Advice({ advice }: { advice: ZoneAdvice }) {
  const { t } = useTranslation();
  const percent = (share: number) => t('common.percent', { value: Math.round(share * 100) });
  const facts = [
    ['recommended', t('map.zone', { code: advice.recommended_zone })],
    ['risk', percent(advice.risk)],
    ['minimaxNodes', advice.minimax.nodes],
    ['alphaBetaNodes', advice.alpha_beta.nodes],
  ] as const;
  return (
    <>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {facts.map(([key, value]) => (
          <div
            key={key}
            className="flex flex-col-reverse justify-end rounded-lg border border-line p-3"
          >
            <dt className="text-xs text-fg-muted">{t(`minimax.${key}`)}</dt>
            <dd className="text-xl font-bold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <p role="status" className="rounded-lg border border-line bg-surface p-3 text-sm">
        <AiExplanation area="search" text={advice.explanation} />
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-right text-sm tabular-nums">
          <thead className="text-fg-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 text-left font-semibold">
                {t('spot.zone')}
              </th>
              {['free', 'value', 'worstRisk'].map((key) => (
                <th key={key} scope="col" className="px-3 py-2 font-semibold">
                  {t(`minimax.${key}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {advice.zones.map((zone) => (
              <tr
                key={zone.zone}
                className={`border-t border-line ${zone.zone === advice.recommended_zone ? 'font-bold' : ''}`}
              >
                <th scope="row" className="py-2 pr-3 text-left">
                  {zone.zone}
                </th>
                <td className="px-3 py-2">{zone.free}</td>
                <td className="px-3 py-2">{zone.value.toFixed(2)}</td>
                <td className="px-3 py-2">{percent(zone.risk)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">
        {t('minimax.turnHint', { count: advice.rivals_per_turn, minutes: advice.turn_minutes })}
      </p>
    </>
  );
}
