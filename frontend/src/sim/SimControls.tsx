import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSimControl, type ScenarioKey, type SimPolicy, type SimState } from '../api/sim';
import { Icon } from '../components/Icon';
import { ErrorState } from '../components/States';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';

const POLICIES: SimPolicy[] = ['ai', 'random'];

/** Scenario, policy and speed; start, pause and reset. */
export function SimControls({
  state,
  scenario,
  onScenario,
}: {
  state: SimState;
  scenario: ScenarioKey;
  onScenario: (key: ScenarioKey) => void;
}) {
  const { t } = useTranslation();
  const control = useSimControl();
  const [policy, setPolicy] = useState<SimPolicy>(state.policy ?? 'ai');
  const [speed, setSpeed] = useState(state.speed);
  const isRunning = state.status === 'running';
  // Show what the server runs once it runs something.
  const [shown, setShown] = useState(state.policy);
  if (state.policy !== shown) {
    setShown(state.policy);
    if (state.policy) setPolicy(state.policy);
  }

  const start = (next: { scenario?: ScenarioKey; policy?: SimPolicy; speed?: number }) =>
    control.mutate({
      kind: 'start',
      scenario: next.scenario ?? scenario,
      policy: next.policy ?? policy,
      speed: next.speed ?? speed,
    });

  return (
    <section aria-labelledby="sim-controls" className="grid gap-3">
      <h2 id="sim-controls" className="sr-only">
        {t('sim.controls')}
      </h2>
      <label className="grid gap-1 text-sm font-semibold">
        {t('sim.scenario')}
        <select
          value={scenario}
          disabled={control.isPending}
          onChange={(e) => onScenario(e.target.value as ScenarioKey)}
          className="min-h-11 rounded-lg border border-line bg-surface px-2 font-normal"
        >
          {state.scenarios.map((s) => (
            <option key={s.key} value={s.key}>
              {t(`sim.scenarios.${s.key}.name`)} ({s.start}–{s.end})
            </option>
          ))}
        </select>
      </label>
      <p className="text-sm text-fg-muted">{t(`sim.scenarios.${scenario}.text`)}</p>

      <div
        role="group"
        aria-label={t('sim.policy')}
        className="flex rounded-lg border border-line p-0.5"
      >
        {POLICIES.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={policy === key}
            disabled={control.isPending}
            onClick={() => {
              setPolicy(key);
              // Another policy is another run: it starts again from the seed state.
              if (isRunning) start({ policy: key });
            }}
            className={`min-h-10 flex-1 rounded-md px-2 text-sm font-semibold ${
              policy === key ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
            }`}
          >
            {t(`sim.policies.${key}`)}
          </button>
        ))}
      </div>

      <label className="grid gap-1 text-sm font-semibold">
        <span className="flex justify-between gap-2">
          {t('sim.speed')}
          <span className="font-normal text-fg-muted">{t('sim.speedValue', { value: speed })}</span>
        </span>
        <input
          type="range"
          min={state.min_speed}
          max={state.max_speed}
          step={0.5}
          value={speed}
          onChange={(e) => setSpeed(Number(e.target.value))}
          // Applied when the slider is let go, not on every step.
          onPointerUp={() => isRunning && start({})}
          onKeyUp={() => isRunning && start({})}
          className="accent-accent"
        />
      </label>

      <div className="flex flex-wrap gap-2">
        {isRunning ? (
          <button
            type="button"
            disabled={control.isPending}
            onClick={() => control.mutate({ kind: 'pause' })}
            className={`${PRIMARY_BUTTON} flex-1`}
          >
            <Icon name="pause" />
            {t('sim.pause')}
          </button>
        ) : (
          <button
            type="button"
            disabled={control.isPending}
            onClick={() => start({})}
            className={`${PRIMARY_BUTTON} flex-1`}
          >
            <Icon name="play" />
            {t(
              state.status === 'paused' && state.scenario === scenario ? 'sim.resume' : 'sim.start',
            )}
          </button>
        )}
        <button
          type="button"
          disabled={control.isPending || (!state.dirty && state.status === 'idle')}
          onClick={() => control.mutate({ kind: 'reset' })}
          className={`${SECONDARY_BUTTON} flex-1`}
        >
          <Icon name="restart" />
          {t('sim.reset')}
        </button>
      </div>
      {state.dirty && !isRunning && <p className="text-xs text-fg-muted">{t('sim.dirty')}</p>}
      {control.error && <ErrorState error={control.error} />}
    </section>
  );
}
