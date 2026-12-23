import { useTranslation } from 'react-i18next';
import { SimulatedData } from '../components/badges';
import { ClustersSection } from '../forecast/ClustersSection';
import { ForecastSection } from '../forecast/ForecastSection';
import { MetricsSection } from '../forecast/MetricsSection';

/** The forecasts, how good the models are, and the kinds of drivers; the server checks the role. */
export function Analytics() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4 sm:gap-5">
      <p className="max-w-2xl text-fg-muted">{t('pages.analytics')}</p>
      <SimulatedData />
      <ForecastSection />
      <MetricsSection />
      <ClustersSection />
    </div>
  );
}
