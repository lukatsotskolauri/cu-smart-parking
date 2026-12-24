import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useReplaceTariff, useTariffs, type TariffBand } from '../api/admin';
import type { SpotType } from '../api/parking';
import { formatMoney } from '../api/payments';
import { Icon } from '../components/Icon';
import { ErrorState, LoadingState } from '../components/States';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { Card, INPUT } from './parts';

const TYPES: SpotType[] = ['regular', 'vip', 'disabled', 'staff', 'ev'];
const DAYS = [0, 1, 2, 3, 4, 5, 6];
const BANDS = ['peak', 'day', 'evening', 'night'];

type Band = Omit<TariffBand, 'spot_type'>;

const hhmm = (time: string) => time.slice(0, 5);

/** The price bands of every spot type; they must cover the week exactly once. */
export function TariffsAdmin() {
  const { t, i18n } = useTranslation();
  const tariffs = useTariffs();
  if (tariffs.error)
    return <ErrorState error={tariffs.error} onRetry={() => void tariffs.refetch()} />;
  if (!tariffs.data) return <LoadingState shape="cards" />;
  const data = tariffs.data;
  return (
    <div className="stagger grid gap-4">
      <p className="text-sm text-fg-muted">
        {t('admin.tariffs.intro', {
          unit: data.unit_minutes,
          overtime: formatMoney(t, data.overtime_surcharge_per_hour, i18n.language),
          noShow: formatMoney(t, data.no_show_fee, i18n.language),
        })}
      </p>
      {TYPES.map((type) => (
        <TypeBands
          key={type}
          type={type}
          bands={data.bands.filter((b) => b.spot_type === type)}
          fallback={data.fallback_type}
        />
      ))}
    </div>
  );
}

function TypeBands({
  type,
  bands,
  fallback,
}: {
  type: SpotType;
  bands: Band[];
  fallback: SpotType;
}) {
  const { t } = useTranslation();
  const replace = useReplaceTariff();
  const [draft, setDraft] = useState<Band[]>(bands);
  const saved = JSON.stringify(bands);
  const [loaded, setLoaded] = useState(saved);
  if (saved !== loaded) {
    setLoaded(saved);
    setDraft(bands);
  }
  const isDirty = JSON.stringify(draft) !== saved;
  const update = (index: number, patch: Partial<Band>) =>
    setDraft(draft.map((b, i) => (i === index ? { ...b, ...patch } : b)));

  return (
    <Card title={t(`spot.types.${type}`)}>
      {draft.length === 0 && (
        <p className="text-sm text-fg-muted">
          {t('admin.tariffs.noBands', { type: t(`spot.types.${fallback}`) })}
        </p>
      )}
      <ul className="grid gap-2">
        {draft.map((band, index) => (
          <li key={index} className="grid gap-2 rounded-control border border-line p-3">
            <fieldset className="flex flex-wrap gap-1">
              <legend className="sr-only">{t('admin.tariffs.days')}</legend>
              {DAYS.map((day) => {
                const on = band.weekdays.includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      update(index, {
                        weekdays: on
                          ? band.weekdays.filter((d) => d !== day)
                          : [...band.weekdays, day].sort(),
                      })
                    }
                    className={`min-h-11 min-w-11 rounded-chip border px-1.5 text-sm font-semibold ${
                      on ? 'border-accent bg-accent text-accent-fg' : 'border-line text-fg-muted'
                    }`}
                  >
                    {t(`admin.tariffs.weekdays.${day}`)}
                  </button>
                );
              })}
            </fieldset>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-[1fr_1fr_1fr_1fr_1fr_auto] sm:items-end">
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                {t('admin.tariffs.band')}
                <select
                  value={band.band}
                  onChange={(e) => update(index, { band: e.target.value })}
                  className={`${INPUT} font-normal`}
                >
                  {[...new Set([...BANDS, band.band])].map((b) => (
                    <option key={b} value={b}>
                      {t(`tariffs.bands.${b}`, { defaultValue: b })}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                {t('admin.tariffs.from')}
                <input
                  type="time"
                  value={hhmm(band.start_time)}
                  onChange={(e) => update(index, { start_time: e.target.value })}
                  className={`${INPUT} font-normal`}
                />
              </label>
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                {t('admin.tariffs.to')}
                <input
                  type="time"
                  value={hhmm(band.end_time)}
                  onChange={(e) => update(index, { end_time: e.target.value })}
                  className={`${INPUT} font-normal`}
                />
              </label>
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                {t('admin.tariffs.price')}
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  value={band.price_per_hour}
                  onChange={(e) => update(index, { price_per_hour: e.target.value })}
                  className={`${INPUT} font-normal`}
                />
              </label>
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                {t('admin.tariffs.free')}
                <input
                  type="number"
                  min={0}
                  max={600}
                  value={band.free_minutes}
                  onChange={(e) => update(index, { free_minutes: Number(e.target.value) })}
                  className={`${INPUT} font-normal`}
                />
              </label>
              <button
                type="button"
                onClick={() => setDraft(draft.filter((_, i) => i !== index))}
                aria-label={t('admin.tariffs.remove')}
                className="flex min-h-11 items-center justify-center rounded-control border border-line px-3 hover:border-danger hover:text-danger"
              >
                <Icon name="trash" className="size-5" />
              </button>
            </div>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() =>
            setDraft([
              ...draft,
              {
                weekdays: [0, 1, 2, 3, 4],
                band: 'day',
                start_time: '08:00',
                end_time: '18:00',
                price_per_hour: '1.00',
                free_minutes: 0,
              },
            ])
          }
          className={SECONDARY_BUTTON}
        >
          <Icon name="plus" />
          {t('admin.tariffs.add')}
        </button>
        <button
          type="button"
          disabled={!isDirty || replace.isPending}
          onClick={() =>
            replace.mutate({
              spotType: type,
              bands: draft.map((b) => ({
                ...b,
                start_time: hhmm(b.start_time),
                end_time: hhmm(b.end_time),
              })),
            })
          }
          className={PRIMARY_BUTTON}
        >
          {t('admin.tariffs.save')}
        </button>
        {isDirty && (
          <button
            type="button"
            onClick={() => setDraft(JSON.parse(saved) as Band[])}
            className={SECONDARY_BUTTON}
          >
            {t('admin.tariffs.undo')}
          </button>
        )}
      </div>
      {replace.error && <ErrorState error={replace.error} />}
    </Card>
  );
}
