import { useTranslation } from 'react-i18next';

const STATUSES = [
  { key: 'free', cls: 'bg-status-free text-status-free-fg' },
  { key: 'booked', cls: 'bg-status-booked text-status-booked-fg' },
  { key: 'occupied', cls: 'bg-status-occupied text-status-occupied-fg' },
  { key: 'predicted', cls: 'bg-status-predicted text-status-predicted-fg' },
] as const;

export function StatusLegend() {
  const { t } = useTranslation();
  return (
    <section
      aria-label={t('status.legend')}
      className="rounded-xl border border-line bg-surface-raised p-4 sm:p-6"
    >
      <h2 className="mb-3 text-base font-semibold">{t('status.legend')}</h2>
      <ul className="grid grid-cols-2 gap-2 md:grid-cols-4">
        {STATUSES.map(({ key, cls }) => (
          <li key={key} className={`rounded-lg px-3 py-2 text-center text-sm font-semibold ${cls}`}>
            {t(`status.${key}`)}
          </li>
        ))}
      </ul>
    </section>
  );
}
