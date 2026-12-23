import { useTranslation } from 'react-i18next';
import { useMlMetrics, type Metrics } from '../api/ml';
import { formatMoney } from '../api/payments';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation, AreaBadge, type AiArea } from '../components/badges';
import { formatDay } from '../lib/time';
import { CARD } from './chart';

const ROWS: { key: 'linear' | 'boosting' | 'lstm' | 'persistence' | 'average'; area?: AiArea }[] = [
  { key: 'linear', area: 'machine_learning' },
  { key: 'boosting', area: 'machine_learning' },
  { key: 'lstm', area: 'neural_networks' },
  { key: 'persistence' },
  { key: 'average' },
];

export function MetricsSection() {
  const { t } = useTranslation();
  const { data, error, refetch } = useMlMetrics();
  return (
    <section className={CARD} aria-labelledby="metrics-title">
      <div className="grid gap-1">
        <h2 id="metrics-title" className="text-section font-bold">
          {t('metrics.title')}
        </h2>
        {data && (
          <p className="max-w-2xl text-sm text-fg-muted">
            {t('metrics.intro', {
              trained: formatDay(t, new Date(data.trained_until)),
              from: formatDay(t, new Date(data.test_from)),
              until: formatDay(t, new Date(new Date(data.test_until).getTime() - 1)),
            })}
          </p>
        )}
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !data ? (
        <LoadingState />
      ) : (
        <>
          <p className="text-sm">
            <AiExplanation area="machine_learning" text={data.explanation} />
          </p>
          <MetricsTable data={data} />
          <p className="text-xs text-fg-muted">
            {t('metrics.hint', {
              windows: data.windows,
              weights: data.lstm_weights,
              epochs: data.lstm_epochs,
            })}
          </p>
        </>
      )}
    </section>
  );
}

function MetricsTable({ data }: { data: Metrics }) {
  const { t, i18n } = useTranslation();
  const points = (share: number | undefined) =>
    share === undefined ? '–' : t('metrics.points', { value: (share * 100).toFixed(1) });
  const money = (amount: number | undefined) =>
    amount === undefined ? '–' : formatMoney(t, amount, i18n.language);
  // The best of the models in every column is bold.
  const best = (values: (number | undefined)[]) =>
    Math.min(...values.filter((v) => v !== undefined));
  const columns = [
    (k: string) => data.comparison[k as keyof Metrics['comparison']]?.mae,
    (k: string) => data.comparison[k as keyof Metrics['comparison']]?.mae_day_hours,
    (k: string) => data.regression.occupancy[k as keyof Metrics['regression']['occupancy']]?.mae,
    (k: string) => data.regression.revenue[k as keyof Metrics['regression']['revenue']]?.mae,
  ];
  const bests = columns.map((column) => best(ROWS.map((r) => column(r.key))));
  const headers = ['ahead', 'aheadDay', 'occupancy', 'revenue'];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-right text-sm tabular-nums">
        <thead className="align-bottom text-fg-muted">
          <tr>
            <th scope="col" className="py-2 pr-3 text-left font-semibold">
              {t('metrics.model')}
            </th>
            {headers.map((key) => (
              <th key={key} scope="col" className="px-2 py-2 font-semibold">
                {t(`metrics.columns.${key}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(({ key, area }) => (
            <tr key={key} className="border-t border-line">
              <th scope="row" className="py-2 pr-3 text-left font-normal">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{t(`metrics.models.${key}`)}</span>
                  {area && <AreaBadge area={area} />}
                </span>
              </th>
              {columns.map((column, i) => {
                const value = column(key);
                const text = i === 3 ? money(value) : points(value);
                return (
                  <td
                    key={i}
                    className={`px-2 py-2 whitespace-nowrap ${value === bests[i] ? 'font-bold' : ''}`}
                  >
                    {text}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
