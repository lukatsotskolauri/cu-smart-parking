import { ClustersSection } from '../forecast/ClustersSection';
import { ForecastSection } from '../forecast/ForecastSection';
import { MetricsSection } from '../forecast/MetricsSection';

/** The forecasts, how good the models are, and the kinds of drivers; the server checks the role. */
export function Analytics() {
  return (
    <div className="grid gap-4 sm:gap-5">
      <ForecastSection />
      <MetricsSection />
      <ClustersSection />
    </div>
  );
}
