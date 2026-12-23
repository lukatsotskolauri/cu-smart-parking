import { loadLevel, LOAD_STYLE } from '../map/status';
import { CountUp } from './CountUp';

/** How full a lot is, in percent. Decorative ring, with the number as text in its middle. */
export function OccupancyRing({
  load,
  text,
  className = 'size-16 text-sm',
}: {
  load: number;
  text: string;
  className?: string;
}) {
  return (
    <span
      className={`relative grid shrink-0 place-items-center rounded-full bg-surface-raised text-fg ${className}`}
    >
      <svg viewBox="0 0 40 40" aria-hidden="true" className="absolute inset-0 -rotate-90">
        <circle cx={20} cy={20} r={16.5} fill="none" strokeWidth={4} className="stroke-line" />
        <circle
          cx={20}
          cy={20}
          r={16.5}
          fill="none"
          strokeWidth={4}
          pathLength={100}
          strokeDasharray={`${load} 100`}
          className={`transition-all duration-500 ${LOAD_STYLE[loadLevel(load)].ring}`}
        />
      </svg>
      <span className="relative font-bold">
        <CountUp text={text} />
      </span>
    </span>
  );
}
