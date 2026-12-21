import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { HmmDay, HmmStep, SpotState } from '../api/predict';
import { formatTime } from '../lib/time';
import { STATUS_STYLE } from '../map/status';

/** 08:00 to 20:00 in steps of five minutes. */
const STEPS = 144;
const HOURS = [8, 11, 14, 17, 20];
const HEIGHT = 40;

/** Stretches of steps that are in one state. */
function runs(steps: HmmStep[], state: SpotState, key: 'viterbi' | 'actual') {
  const found: { start: number; length: number }[] = [];
  steps.forEach((step, i) => {
    if (step[key] !== state) return;
    const last = found.at(-1);
    if (last && last.start + last.length === i) last.length += 1;
    else found.push({ start: i, length: 1 });
  });
  return found;
}

/** One lane per state, so that the colors are not needed to tell the states apart. */
export function HmmTimeline({ data }: { data: HmmDay }) {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<number | null>(null);
  const { steps, states } = data;
  if (steps.length === 0) return null;
  const index = Math.min(chosen ?? steps.length - 1, steps.length - 1);
  const step = steps[index];
  const percent = (share: number) => t('common.percent', { value: Math.round(share * 100) });

  const area = (state: number) => {
    const tops = steps.map(({ belief }, i) => {
      const y = HEIGHT * (1 - belief[state]);
      return `L${i} ${y}L${i + 1} ${y}`;
    });
    return `M0 ${HEIGHT}${tops.join('')}L${steps.length} ${HEIGHT}Z`;
  };

  return (
    <div className="grid gap-4">
      <dl data-readout className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
        {[
          [t('hmm.time'), formatTime(new Date(step.at))],
          [t('hmm.observation'), t(`hmm.symbols.${step.observation}`)],
          ['Viterbi', t(`hmm.states.${step.viterbi}`)],
          [t('hmm.actual'), t(`hmm.states.${step.actual}`)],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-fg-muted">{label}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>

      <div
        className="grid touch-pan-y gap-3"
        onPointerMove={(e) => {
          const plot = e.currentTarget.querySelector('[data-plot]')!.getBoundingClientRect();
          const at = Math.floor(((e.clientX - plot.left) / plot.width) * STEPS);
          setChosen(Math.max(0, Math.min(at, steps.length - 1)));
        }}
      >
        {states.map((state, i) => (
          <div key={state} data-lane={state} className="grid gap-1">
            <p className="flex justify-between text-sm">
              <span className="font-semibold">{t(`hmm.states.${state}`)}</span>
              <span className="tabular-nums">{percent(step.belief[i])}</span>
            </p>
            <svg
              data-plot
              viewBox={`0 0 ${STEPS} ${HEIGHT + 14}`}
              preserveAspectRatio="none"
              aria-hidden="true"
              className="h-16 w-full rounded-sm bg-surface"
            >
              <path
                d={area(i)}
                className={STATUS_STYLE[state].fill}
                fillOpacity={0.45}
                stroke="none"
              />
              {runs(steps, state, 'viterbi').map(({ start, length }) => (
                <rect
                  key={start}
                  x={start}
                  y={HEIGHT + 1}
                  width={length}
                  height={6}
                  className={STATUS_STYLE[state].fill}
                />
              ))}
              {runs(steps, state, 'actual').map(({ start, length }) => (
                <rect
                  key={start}
                  x={start}
                  y={HEIGHT + 9}
                  width={length}
                  height={3}
                  className="fill-fg"
                />
              ))}
              <line
                x1={index + 0.5}
                x2={index + 0.5}
                y1={0}
                y2={HEIGHT + 14}
                vectorEffect="non-scaling-stroke"
                strokeWidth={1.5}
                className="stroke-fg"
              />
            </svg>
          </div>
        ))}
        <div aria-hidden="true" className="flex justify-between text-xs text-fg-muted tabular-nums">
          {HOURS.map((hour) => (
            <span key={hour}>{String(hour).padStart(2, '0')}:00</span>
          ))}
        </div>
      </div>

      <label className="grid gap-1 text-sm">
        {t('hmm.scrub')}
        <input
          type="range"
          min={0}
          max={steps.length - 1}
          value={index}
          aria-valuetext={formatTime(new Date(step.at))}
          onChange={(e) => setChosen(Number(e.target.value))}
          className="h-8 w-full accent-accent"
        />
      </label>

      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-fg-muted">
        <li className="flex items-center gap-1.5">
          <span className="h-3 w-4 rounded-t-sm bg-fg-muted/45" />
          {t('hmm.legend.belief')}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="h-2 w-4 bg-fg-muted" />
          {t('hmm.legend.viterbi')}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="h-0.75 w-4 bg-fg" />
          {t('hmm.legend.actual')}
        </li>
      </ul>
    </div>
  );
}
