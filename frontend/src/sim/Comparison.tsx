import { useTranslation } from 'react-i18next';
import { formatMoney } from '../api/payments';
import { useComparison, useStartComparison, type ScenarioKey, type SimMetrics } from '../api/sim';
import { ErrorState } from '../components/States';
import { SECONDARY_BUTTON } from '../components/buttons';

type Row = {
  key: string;
  value: (m: SimMetrics) => number | null;
  /** Whether a smaller number is the better one. */
  lower: boolean;
  format: 'meters' | 'percent' | 'count' | 'money';
};

const ROWS: Row[] = [
  { key: 'avgWalk', value: (m) => m.avg_walk_m, lower: true, format: 'meters' },
  { key: 'avgDrive', value: (m) => m.avg_drive_m, lower: true, format: 'meters' },
  { key: 'balance', value: (m) => m.balance_score, lower: false, format: 'percent' },
  { key: 'avgMaxLoad', value: (m) => m.avg_max_load, lower: true, format: 'percent' },
  { key: 'booked', value: (m) => m.booked, lower: false, format: 'count' },
  { key: 'noSpot', value: (m) => m.no_spot, lower: true, format: 'count' },
  { key: 'revenue', value: (m) => Number(m.revenue), lower: false, format: 'money' },
];

/** The same drivers twice, with the AI and with random spots; nothing of it is kept. */
export function Comparison({ scenario, isRunning }: { scenario: ScenarioKey; isRunning: boolean }) {
  const { t, i18n } = useTranslation();
  const comparison = useComparison();
  const start = useStartComparison();
  const current = comparison.data;
  const isBusy = current?.status === 'running' || start.isPending;
  const ai = current?.results.ai;
  const random = current?.results.random;

  const show = (row: Row, value: number | null) => {
    if (value === null) return t('sim.none');
    if (row.format === 'meters') return t('sim.meters', { value: Math.round(value) });
    if (row.format === 'percent') return t('common.percent', { value: Math.round(value * 100) });
    if (row.format === 'money') return formatMoney(t, value, i18n.language);
    return String(value);
  };
  const difference = (row: Row) => {
    const a = ai && row.value(ai);
    const b = random && row.value(random);
    if (a === null || a === undefined || b === null || b === undefined || a === b) return null;
    const better = row.lower ? a < b : a > b;
    const change =
      row.format === 'percent'
        ? t('sim.points', { value: Math.round(Math.abs(a - b) * 100) })
        : b === 0
          ? show(row, Math.abs(a - b))
          : t('common.percent', { value: Math.round((Math.abs(a - b) / Math.abs(b)) * 100) });
    return { better, text: t(better ? 'sim.better' : 'sim.worse', { change }) };
  };

  return (
    <section aria-labelledby="sim-compare" className="grid gap-3">
      <h2 id="sim-compare" className="font-bold">
        {t('sim.compare')}
      </h2>
      <p className="text-sm text-fg-muted">{t('sim.compareText')}</p>
      <button
        type="button"
        disabled={isBusy || isRunning}
        onClick={() => start.mutate(scenario)}
        className={SECONDARY_BUTTON}
      >
        {t(isBusy ? 'sim.comparing' : 'sim.compareButton', {
          scenario: t(`sim.scenarios.${scenario}.name`),
        })}
      </button>
      {isRunning && <p className="text-xs text-fg-muted">{t('sim.compareWhilePaused')}</p>}
      {current?.status === 'running' && (
        <div
          role="progressbar"
          aria-label={t('sim.comparing')}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(current.progress * 100)}
          className="h-1.5 overflow-hidden rounded-full bg-surface"
        >
          <div className="h-full bg-accent" style={{ width: `${current.progress * 100}%` }} />
        </div>
      )}
      {current?.status === 'failed' && (
        <p role="alert" className="text-danger">
          {t('sim.compareFailed')}
        </p>
      )}
      {(start.error ?? comparison.error) && <ErrorState error={start.error ?? comparison.error} />}
      {ai && random && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="pb-1 text-left text-fg-muted">
              {t('sim.compareCaption', {
                scenario: t(`sim.scenarios.${current.scenario}.name`),
                drivers: ai.drivers,
              })}
            </caption>
            <thead>
              <tr className="border-b border-line text-left">
                <th scope="col" className="py-1 pr-2 font-semibold">
                  {t('sim.metric')}
                </th>
                <th scope="col" className="px-2 py-1 text-right font-semibold">
                  {t('sim.policies.ai')}
                </th>
                <th scope="col" className="px-2 py-1 text-right font-semibold">
                  {t('sim.policies.random')}
                </th>
                <th scope="col" className="py-1 pl-2 text-right font-semibold">
                  {t('sim.difference')}
                </th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((row) => {
                const diff = difference(row);
                return (
                  <tr key={row.key} className="border-b border-line last:border-0">
                    <th scope="row" className="py-1 pr-2 text-left font-normal">
                      {t(`sim.tiles.${row.key}`)}
                    </th>
                    <td className="px-2 py-1 text-right tabular-nums">
                      {show(row, row.value(ai))}
                    </td>
                    <td className="px-2 py-1 text-right tabular-nums">
                      {show(row, row.value(random))}
                    </td>
                    <td className="py-1 pl-2 text-right font-semibold whitespace-nowrap">
                      {diff ? (
                        <span
                          className={
                            diff.better
                              ? 'rounded-md bg-status-free px-1.5 text-status-free-fg'
                              : 'text-danger'
                          }
                        >
                          {diff.text}
                        </span>
                      ) : (
                        <span className="text-fg-muted">{t('sim.same')}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
