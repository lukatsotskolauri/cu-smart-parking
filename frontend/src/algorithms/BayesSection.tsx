import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useZones } from '../api/parking';
import { LECTURE_PHASES, useFreeSoon, type Conditions, type FreeSoon } from '../api/predict';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { SECONDARY_BUTTON } from '../components/buttons';
import { Select } from './Select';
import { CARD } from './fields';

const HORIZONS = [15, 30];
const HOURS = Array.from({ length: 24 }, (_, hour) => hour);
/** Monday first; the texts count from Sunday. */
const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6];

export function BayesSection() {
  const { t } = useTranslation();
  const zones = useZones(true).data ?? [];
  const [horizon, setHorizon] = useState(15);
  const [zone, setZone] = useState('A');
  /** The other conditions are those of this moment. */
  const [chosen, setChosen] = useState<Partial<Conditions>>({});
  const { data, error, refetch, isPlaceholderData } = useFreeSoon(horizon, zone, chosen);

  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <LoadingState />;
  const shown = { ...data.conditions, ...chosen, zone };
  const { weekday, hour, lecture, leaving_soon } = shown;
  // Fix all of them, so that the others do not move on with the clock.
  const edit = (change: Partial<Conditions>) =>
    setChosen({ weekday, hour, lecture, leaving_soon, ...change });

  return (
    <>
      <section className={CARD}>
        <div className="grid gap-3 min-[420px]:grid-cols-2 lg:grid-cols-3">
          <Select
            label={t('bayes.horizon')}
            value={horizon}
            options={HORIZONS.map((n) => ({ value: n, label: t('bayes.within', { count: n }) }))}
            onChange={setHorizon}
          />
          <Select
            label={t('bayes.features.zone')}
            value={zone}
            options={zones.map(({ code }) => ({ value: code, label: t('map.zone', { code }) }))}
            onChange={setZone}
          />
          <Select
            label={t('bayes.features.weekday')}
            value={weekday}
            options={WEEKDAYS.map((n) => ({
              value: n,
              label: t(`date.weekdays.${(n + 1) % 7}`),
            }))}
            onChange={(value) => edit({ weekday: value })}
          />
          <Select
            label={t('bayes.features.hour')}
            value={hour}
            options={HOURS.map((n) => ({ value: n, label: hourRange(n) }))}
            onChange={(value) => edit({ hour: value })}
          />
          <Select
            label={t('bayes.features.lecture')}
            value={lecture}
            options={LECTURE_PHASES.map((phase) => ({
              value: phase,
              label: t(`bayes.lecture.${phase}`),
            }))}
            onChange={(value) => edit({ lecture: value })}
          />
          <Select
            label={t('bayes.features.leaving_soon')}
            value={leaving_soon}
            options={[false, true].map((value) => ({
              value,
              label: t(value ? 'bayes.pressed' : 'bayes.notPressed'),
            }))}
            onChange={(value) => edit({ leaving_soon: value })}
          />
        </div>
        <button
          type="button"
          disabled={Object.keys(chosen).length === 0}
          onClick={() => setChosen({})}
          className={`${SECONDARY_BUTTON} justify-self-start`}
        >
          {t('bayes.useNow')}
        </button>
        <Result data={data} isOld={isPlaceholderData} />
      </section>
      <section className={CARD}>
        <h2 className="text-lg font-bold">{t('bayes.counts')}</h2>
        <Evidence data={data} />
      </section>
    </>
  );
}

const hourRange = (hour: number) => {
  const text = String(hour).padStart(2, '0');
  return `${text}:00–${text}:59`;
};

const usePercent = () => {
  const { t } = useTranslation();
  return (share: number) => {
    const value = share * 100;
    return t('common.percent', { value: value.toFixed(value < 10 || value > 99 ? 1 : 0) });
  };
};

function Result({ data, isOld }: { data: FreeSoon; isOld: boolean }) {
  const { t } = useTranslation();
  const percent = usePercent();
  const now = data.zone_now;
  return (
    <div role="status" className={`grid gap-3 ${isOld ? 'opacity-60' : ''}`}>
      <div className="grid gap-1">
        <p data-probability className="text-4xl font-bold">
          {percent(data.probability)}
        </p>
        <div aria-hidden="true" className="h-2.5 overflow-hidden rounded-sm bg-map-zone">
          <div className="h-full bg-accent" style={{ width: `${data.probability * 100}%` }} />
        </div>
      </div>
      <p className="text-sm">
        <AiExplanation area="uncertainty" text={data.explanation} />
      </p>
      {now && (
        <p className="text-sm text-fg-muted">
          {t('bayes.zoneNow', {
            zone: data.conditions.zone,
            cars: now.cars,
            leaving: now.leaving_soon,
            expected: now.expected_free.toFixed(1),
            any: percent(now.any_free),
          })}
        </p>
      )}
    </div>
  );
}

/** How every condition moves the odds, with the counts it comes from. */
function Evidence({ data }: { data: FreeSoon }) {
  const { t } = useTranslation();
  const percent = usePercent();
  const { conditions } = data;
  const value: Record<keyof Conditions, string> = {
    zone: conditions.zone,
    weekday: t(`date.weekdays.${(conditions.weekday + 1) % 7}`),
    hour: hourRange(conditions.hour),
    lecture: t(`bayes.lecture.${conditions.lecture}`),
    leaving_soon: t(conditions.leaving_soon ? 'bayes.pressed' : 'bayes.notPressed'),
  };
  const odds = (p: number) => p / (1 - p);
  const factor = (x: number) => `× ${x.toFixed(x < 0.1 ? 3 : 2)}`;
  const { yes_total, no_total } = data.evidence[0];
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-right text-sm tabular-nums">
          <thead className="align-bottom text-fg-muted">
            <tr>
              <th scope="col" className="py-2 pr-3 text-left font-semibold">
                {t('bayes.condition')}
              </th>
              {['left', 'stayed', 'factor'].map((key) => (
                <th key={key} scope="col" className="py-2 pl-3 font-semibold">
                  {t(`bayes.${key}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="border-t border-line">
              <th scope="row" className="py-2 pr-3 text-left font-semibold">
                {t('bayes.prior')}
              </th>
              <td className="py-2 pl-3">{yes_total}</td>
              <td className="py-2 pl-3">{no_total}</td>
              <td className="py-2 pl-3">{odds(data.prior).toFixed(3)}</td>
            </tr>
            {data.evidence.map((e) => (
              <tr key={e.feature} className="border-t border-line">
                <th scope="row" className="py-2 pr-3 text-left font-normal">
                  <span className="block text-xs text-fg-muted">
                    {t(`bayes.features.${e.feature}`)}
                  </span>
                  <span className="font-semibold">{value[e.feature]}</span>
                </th>
                {[
                  { p: e.p_if_yes, count: e.yes_count },
                  { p: e.p_if_no, count: e.no_count },
                ].map(({ p, count }, index) => (
                  <td key={index} className="py-2 pl-3">
                    {percent(p)}
                    <span className="block text-xs text-fg-muted">{count}</span>
                  </td>
                ))}
                <td className="py-2 pl-3 font-semibold">{factor(e.p_if_yes / e.p_if_no)}</td>
              </tr>
            ))}
            <tr className="border-t border-line font-bold">
              <th scope="row" className="py-2 pr-3 text-left" colSpan={3}>
                {t('bayes.resultOdds')}
              </th>
              <td className="py-2 pl-3">{odds(data.probability).toFixed(3)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-muted">{t('bayes.hint')}</p>
    </>
  );
}
