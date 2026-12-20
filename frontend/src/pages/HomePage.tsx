import { useTranslation } from 'react-i18next';
import { useHealth } from '../api/health';
import { StatusLegend } from '../components/StatusLegend';

const TZ = 'Asia/Tbilisi';

export function HomePage() {
  const { t, i18n } = useTranslation();
  const { data, isPending, isError, refetch } = useHealth();

  const value = (v: string) => t(`health.values.${v}`, { defaultValue: v });
  const formatTime = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language === 'ka' ? 'ka-GE' : 'en-GB', {
      dateStyle: 'medium',
      timeStyle: 'medium',
      timeZone: TZ,
    }).format(new Date(iso));

  return (
    <main className="mx-auto grid max-w-5xl gap-4 px-4 py-6 sm:px-6 lg:grid-cols-2">
      <section
        className="rounded-xl border border-line bg-surface-raised p-4 sm:p-6"
        aria-live="polite"
      >
        <h2 className="mb-3 text-base font-semibold">{t('health.title')}</h2>
        {isPending && <p className="text-fg-muted">{t('health.loading')}</p>}
        {isError && (
          <div className="flex flex-wrap items-center gap-3">
            <span className="rounded-md bg-status-occupied px-2 py-1 text-sm font-semibold text-status-occupied-fg">
              {t('health.error')}
            </span>
            <button
              type="button"
              onClick={() => void refetch()}
              className="rounded-lg border border-line px-3 py-1.5 text-sm font-semibold"
            >
              {t('health.retry')}
            </button>
          </div>
        )}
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
            <dd>{formatTime(data.virtual_time)}</dd>
            <dt className="text-fg-muted">{t('health.timezone')}</dt>
            <dd>{data.timezone}</dd>
            <dt className="text-fg-muted">{t('health.version')}</dt>
            <dd>{data.version}</dd>
          </dl>
        )}
      </section>
      <StatusLegend />
    </main>
  );
}
