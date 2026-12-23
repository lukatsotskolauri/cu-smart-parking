import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  FORECAST_HOURS,
  FORECAST_MODELS,
  useForecast,
  type Forecast,
  type ForecastModel,
  type ForecastTarget,
} from '../api/ml';
import { zoneName } from '../api/parking';
import { formatMoney } from '../api/payments';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { formatTime } from '../lib/time';
import { ForecastChart } from './ForecastChart';
import { CARD, ticks } from './chart';
import { Toggle } from './Toggle';

export function ForecastSection() {
  const { t, i18n } = useTranslation();
  const [model, setModel] = useState<ForecastModel>('boosting');
  const [target, setTarget] = useState<ForecastTarget>('occupancy');
  const { data, error, refetch, isPlaceholderData } = useForecast(model, target);

  const percent = (share: number) => t('common.percent', { value: Math.round(share * 100) });
  const money = (amount: number) => formatMoney(t, amount, i18n.language);
  const format = target === 'occupancy' ? percent : money;

  return (
    <section className={CARD} aria-labelledby="forecast-title">
      <div className="grid gap-1">
        <h2 id="forecast-title" className="text-section font-bold">
          {t('forecast.title', { count: FORECAST_HOURS })}
        </h2>
        <p className="max-w-2xl text-sm text-fg-muted">{t('forecast.intro')}</p>
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-3">
        <Toggle
          label={t('forecast.model')}
          value={model}
          options={FORECAST_MODELS.map((value) => ({
            value,
            label: t(`forecast.models.${value}`),
            // The LSTM forecasts occupancy only.
            disabled: value === 'lstm' && target === 'revenue',
          }))}
          onChange={setModel}
        />
        <Toggle
          label={t('forecast.target')}
          value={target}
          options={(['occupancy', 'revenue'] as const).map((value) => ({
            value,
            label: t(`forecast.targets.${value}`),
            disabled: value === 'revenue' && model === 'lstm',
          }))}
          onChange={setTarget}
        />
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !data ? (
        <LoadingState shape="chart" />
      ) : (
        <div className={`grid gap-4 ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <p className="text-sm">
            <AiExplanation area={data.area} text={data.explanation} />
          </p>
          <Legend />
          <Charts data={data} format={format} />
          <ForecastTable data={data} format={format} />
        </div>
      )}
    </section>
  );
}

function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm" aria-label={t('forecast.legend')}>
      <li className="flex items-center gap-2">
        <svg width="28" height="10" aria-hidden="true">
          <line x1="0" x2="28" y1="5" y2="5" strokeWidth="2" className="stroke-fg" />
          <circle cx="14" cy="5" r="3" className="fill-fg" />
        </svg>
        {t('forecast.actual')}
      </li>
      <li className="flex items-center gap-2">
        <svg width="28" height="10" aria-hidden="true">
          <line x1="0" x2="28" y1="5" y2="5" strokeWidth="2" className="stroke-series-1" />
        </svg>
        {t('forecast.predicted')}
      </li>
    </ul>
  );
}

function Charts({ data, format }: { data: Forecast; format: (value: number) => string }) {
  const { i18n } = useTranslation();
  const values = data.zones.flatMap((z) =>
    z.points.flatMap((p) => [p.actual, p.predicted].filter((v) => v !== null).map(Number)),
  );
  const yTicks =
    data.target === 'occupancy' ? [0, 0.25, 0.5, 0.75, 1] : ticks(Math.max(...values, 1));
  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {data.zones.map((zone) => (
        <ForecastChart
          key={zone.code}
          zone={zone}
          name={`${zone.code} · ${zoneName(zone, i18n.language)}`}
          origin={data.origin}
          yTicks={yTicks}
          format={format}
        />
      ))}
    </div>
  );
}

/** The same numbers as a table, for screen readers and for reading exact values. */
function ForecastTable({ data, format }: { data: Forecast; format: (value: number) => string }) {
  const { t } = useTranslation();
  const hours = data.zones[0]?.points.map((p) => p.at) ?? [];
  const cell = (v: number | string | null) => (v === null ? '–' : format(Number(v)));
  return (
    <details className="text-sm">
      <summary className="min-h-11 cursor-pointer content-center font-semibold">
        {t('forecast.showTable')}
      </summary>
      <div className="overflow-x-auto">
        <table className="w-full text-right tabular-nums">
          <thead className="text-fg-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 text-left font-semibold">
                {t('forecast.hour')}
              </th>
              {data.zones.map((z) => (
                <th key={z.code} scope="col" className="px-2 py-2 font-semibold">
                  {z.code}
                  <span className="block text-xs font-normal">
                    {t('forecast.actual')} / {t('forecast.predicted')}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {hours.map((at, i) => (
              <tr
                key={at}
                className={`border-t border-line ${at === data.origin ? 'font-bold' : ''}`}
              >
                <th scope="row" className="py-1.5 pr-3 text-left font-normal">
                  {formatTime(new Date(at))}
                </th>
                {data.zones.map((z) => (
                  <td key={z.code} className="px-2 py-1.5 whitespace-nowrap">
                    {cell(z.points[i].actual)} / {cell(z.points[i].predicted)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
