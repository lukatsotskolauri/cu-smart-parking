import { useTranslation } from 'react-i18next';
import { PageShell } from '../components/PageShell';
import { PlateReader } from '../scan/PlateReader';

/** Check in with a photo of the car's plate. */
export function PlatePage() {
  const { t } = useTranslation();
  return (
    <PageShell title={t('scan.title')}>
      <section className="rounded-xl border border-line bg-surface-raised p-4 sm:p-6">
        <PlateReader />
      </section>
    </PageShell>
  );
}
