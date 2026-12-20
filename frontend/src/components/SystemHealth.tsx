import { useTranslation } from 'react-i18next';
import { errorText } from '../api/client';
import { useHealth } from '../api/health';
import { formatDay, formatTime } from '../lib/time';

export function SystemHealth() {
  const { t } = useTranslation();
  const { data, error, refetch } = useHealth();
  const value = (v: string) => t(`health.values.${v}`, { defaultValue: v });

  return (
    <section className="rounded-xl border border-line bg-surface-raised p-4 sm:p-6">
      <h2 className="mb-3 text-base font-semibold">{t('health.title')}</h2>
      {error && (
        <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
          <p role="alert" className="font-semibold text-danger">
            {errorText(t, error)}
          </p>
          <button
            type="button"
            onClick={() => void refetch()}
            className="min-h-10 rounded-lg border border-line px-3 font-semibold"
          >
            {t('common.retry')}
          </button>
        </div>
      )}
      {!data && !error && <p className="text-fg-muted">{t('common.loading')}</p>}
      {data && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
          <dt className="text-fg-muted">{t('health.status')}</dt>
          <dd>
            <span
              className={`rounded-md px-2 py-0.5 font-semibold ${
                data.status === 'ok'
                  ? 'bg-status-free text-status-free-fg'
                  : 'bg-status-booked text-status-booked-fg'
              }`}
            >
              {value(data.status)}
            </span>
          </dd>
          <dt className="text-fg-muted">{t('health.database')}</dt>
          <dd>{value(data.database)}</dd>
          <dt className="text-fg-muted">{t('health.dataSource')}</dt>
          <dd>{value(data.data_source)}</dd>
          <dt className="text-fg-muted">{t('health.time')}</dt>
          <dd>
            {formatDay(t, new Date(data.virtual_time))}, {formatTime(new Date(data.virtual_time))}
          </dd>
          <dt className="text-fg-muted">{t('health.timezone')}</dt>
          <dd>{data.timezone}</dd>
          <dt className="text-fg-muted">{t('health.version')}</dt>
          <dd>{data.version}</dd>
        </dl>
      )}
    </section>
  );
}
