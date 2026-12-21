import { useTranslation } from 'react-i18next';
import type { SpotRoute } from '../api/search';

const COLUMNS: { key: string; value: (r: SpotRoute) => number; digits: number }[] = [
  { key: 'cost', value: (r) => r.cost, digits: 1 },
  { key: 'distance', value: (r) => r.distance_m, digits: 1 },
  { key: 'segments', value: (r) => r.path.length - 1, digits: 0 },
  { key: 'nodes', value: (r) => r.nodes_expanded, digits: 0 },
  { key: 'time', value: (r) => r.time_ms, digits: 2 },
];

/** One row per algorithm; the best value of every column is marked. */
export function ComparisonTable({ results }: { results: SpotRoute[] }) {
  const { t } = useTranslation();
  // Compare what is shown, so equal numbers are marked alike.
  const best = COLUMNS.map(({ value, digits }) =>
    Math.min(...results.map((r) => Number(value(r).toFixed(digits)))),
  );
  return (
    <div className="grid gap-2">
      <div className="overflow-x-auto">
        <table className="w-full text-sm whitespace-nowrap tabular-nums">
          <thead className="text-fg-muted">
            <tr className="border-b border-line">
              <th scope="col" className="py-2 pr-4 text-left font-semibold">
                {t('search.algorithm')}
              </th>
              <th scope="col" className="px-3 py-2 text-left font-semibold">
                {t('search.columns.spot')}
              </th>
              {COLUMNS.map(({ key }) => (
                <th key={key} scope="col" className="px-3 py-2 text-right font-semibold">
                  {t(`search.columns.${key}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {results.map((r) => (
              <tr key={r.algorithm} className="border-b border-line last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-semibold">
                  {t(`search.algorithms.${r.algorithm}`)}
                </th>
                <td className="px-3 py-2">{r.spot_code}</td>
                {COLUMNS.map(({ key, value, digits }, index) => {
                  const text = value(r).toFixed(digits);
                  const isBest = Number(text) === best[index];
                  return (
                    <td key={key} className={`px-3 py-2 text-right ${isBest ? 'font-bold' : ''}`}>
                      {text}
                      <span aria-hidden="true" className={isBest ? '' : 'invisible'}>
                        {' ★'}
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">{t('search.tableHint')}</p>
    </div>
  );
}
