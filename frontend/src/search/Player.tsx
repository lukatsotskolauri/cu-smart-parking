import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { RoadGraph, SpotRoute } from '../api/search';
import { AiExplanation } from '../components/badges';
import { Icon } from '../components/Icon';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { GraphView } from './GraphView';

const SPEEDS = [
  { nodesPerSecond: 5, label: 'search.slow' },
  { nodesPerSecond: 20, label: 'search.medium' },
  { nodesPerSecond: 60, label: 'search.fast' },
];
export const DEFAULT_SPEED = 20;

interface Props {
  graph: RoadGraph;
  goals: number[];
  result: SpotRoute;
  /** Nodes per second. */
  speed: number;
  onSpeed: (speed: number) => void;
}

/** Replays the expansion order of one search. */
export function Player({ graph, goals, result, speed, onSpeed }: Props) {
  const { t } = useTranslation();
  const last = result.expansion_order.length;
  const [step, setStep] = useState(1);
  const [wantsToPlay, setWantsToPlay] = useState(false);
  const isDone = step >= last;
  const isPlaying = wantsToPlay && !isDone;

  useEffect(() => {
    if (!isPlaying) return;
    const timer = setInterval(() => setStep((s) => Math.min(s + 1, last)), 1000 / speed);
    return () => clearInterval(timer);
  }, [isPlaying, last, speed]);

  const jump = (to: number) => {
    setWantsToPlay(false);
    setStep(to);
  };
  const toggle = () => {
    if (isDone) setStep(1);
    setWantsToPlay(!isPlaying);
  };

  return (
    <div className="grid gap-3">
      <GraphView graph={graph} goals={goals} result={result} step={step} />
      <Legend />
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={toggle} className={`${PRIMARY_BUTTON} min-w-32`}>
          <Icon name={isPlaying ? 'pause' : isDone ? 'restart' : 'play'} />
          {t(isPlaying ? 'search.pause' : isDone ? 'search.replay' : 'search.play')}
        </button>
        <button
          type="button"
          onClick={() => jump(step + 1)}
          disabled={isDone}
          aria-label={t('search.next')}
          title={t('search.next')}
          className={SECONDARY_BUTTON}
        >
          <Icon name="next" />
        </button>
        <div
          role="group"
          aria-label={t('search.speed')}
          className="flex h-11 items-center rounded-xl border border-line p-0.5"
        >
          {SPEEDS.map(({ nodesPerSecond, label }) => (
            <button
              key={label}
              type="button"
              aria-pressed={nodesPerSecond === speed}
              onClick={() => onSpeed(nodesPerSecond)}
              className="h-full rounded-lg px-3 text-sm font-semibold aria-pressed:bg-accent aria-pressed:text-accent-fg"
            >
              {t(label)}
            </button>
          ))}
        </div>
      </div>
      <label className="grid gap-1 text-sm">
        <span className="tabular-nums">{t('search.step', { step, total: last })}</span>
        <input
          type="range"
          min={1}
          max={last}
          value={step}
          onChange={(e) => jump(Number(e.target.value))}
          className="h-8 w-full accent-accent"
        />
      </label>
      {isDone && (
        <p role="status" className="rounded-lg border border-line bg-surface p-3 text-sm">
          <AiExplanation area="search" text={result.explanation} />
        </p>
      )}
    </div>
  );
}

const SYMBOLS = {
  start: <circle cx={6} cy={6} r={4.5} className="fill-fg" />,
  goal: <rect x={2} y={2} width={8} height={8} className="fill-status-free" />,
  expanded: <circle cx={6} cy={6} r={3} className="fill-status-predicted" />,
  current: (
    <circle
      cx={6}
      cy={6}
      r={4.5}
      strokeWidth={1.5}
      className="fill-status-booked stroke-status-booked-fg"
    />
  ),
  path: <path d="M0 6h12" strokeWidth={3} className="stroke-fg" />,
};

function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-muted">
      {Object.entries(SYMBOLS).map(([key, symbol]) => (
        <li key={key} className="flex items-center gap-1.5">
          <svg viewBox="0 0 12 12" aria-hidden="true" className="size-3">
            {symbol}
          </svg>
          {t(`search.legend.${key}`)}
        </li>
      ))}
    </ul>
  );
}
