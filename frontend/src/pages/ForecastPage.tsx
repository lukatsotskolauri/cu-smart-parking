import { useTranslation } from 'react-i18next';
import { PageShell } from '../components/PageShell';
import { SimulatedData } from '../components/badges';
import { ClustersSection } from '../forecast/ClustersSection';
import { ForecastSection } from '../forecast/ForecastSection';
import { MetricsSection } from '../forecast/MetricsSection';

export function ForecastPage() {
  const { t } = useTranslation();
  return (
    <PageShell title={t('nav.forecast')}>
      <p className="max-w-2xl text-fg-muted">{t('pages.forecast')}</p>
      <SimulatedData />
      <ForecastSection />
      <MetricsSection />
      <ClustersSection />
    </PageShell>
  );
}
