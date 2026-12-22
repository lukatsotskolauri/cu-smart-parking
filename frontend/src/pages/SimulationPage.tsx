import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSimulation, type ScenarioKey } from '../api/sim';
import { ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { SimulatedBadge } from '../components/badges';
import { Comparison } from '../sim/Comparison';
import { DecisionLog } from '../sim/DecisionLog';
import { LiveMap } from '../sim/LiveMap';
import { SimControls } from '../sim/SimControls';
import { SimMetrics } from '../sim/SimMetrics';
import { useSessionStore } from '../stores/session';

/** The presentation simulator: the map fills while the side panel shows what the AI decided. */
export function SimulationPage() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.token !== null);
  if (!isLoggedIn)
    return (
      <div className="p-4">
        <LoginNeeded from="/simulation" text={t('sim.loginNeeded')} />
      </div>
    );
  return <Simulation />;
}

function Simulation() {
  const { t } = useTranslation();
  const sim = useSimulation();
  const [scenario, setScenario] = useState<ScenarioKey>('peak');
  const running = sim.data?.scenario;
  const [shown, setShown] = useState(running);
  if (running !== shown) {
    setShown(running);
    if (running) setScenario(running);
  }

  if (sim.error && !sim.data)
    return (
      <div className="p-4">
        <ErrorState error={sim.error} onRetry={() => void sim.refetch()} />
      </div>
    );
  if (!sim.data) return <LoadingState />;
  const state = sim.data;

  return (
    <div className="flex h-full flex-col md:flex-row">
      <div className="flex h-[55vh] shrink-0 flex-col md:h-auto md:min-w-0 md:flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-surface-raised px-3 py-2">
          <h1 className="text-lg font-bold">{t('sim.title')}</h1>
          <SimulatedBadge />
          <span className="text-sm text-fg-muted">{t(`sim.status.${state.status}`)}</span>
        </div>
        <LiveMap />
      </div>
      <aside
        aria-label={t('sim.panel')}
        className="grid content-start gap-5 border-line bg-surface-raised p-4 md:w-96 md:overflow-y-auto md:border-l lg:w-[26rem]"
      >
        <p className="text-sm text-fg-muted">{t('sim.intro')}</p>
        <SimControls state={state} scenario={scenario} onScenario={setScenario} />
        {state.metrics && <SimMetrics metrics={state.metrics} />}
        <DecisionLog log={sim.log} />
        <Comparison scenario={scenario} isRunning={state.status === 'running'} />
      </aside>
    </div>
  );
}
