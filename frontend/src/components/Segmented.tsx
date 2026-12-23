import type { ReactNode } from 'react';

/** A choice between a few equal options; the mark slides to the chosen one. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; content: ReactNode; lang?: string }[];
  onChange: (value: T) => void;
}) {
  const index = options.findIndex((o) => o.value === value);
  return (
    <div
      role="group"
      aria-label={label}
      className="relative grid shrink-0 auto-cols-fr grid-flow-col rounded-control border border-line bg-surface p-px"
    >
      <span
        aria-hidden="true"
        className="absolute inset-y-px left-px rounded-[calc(var(--radius-control)-3px)] bg-accent shadow-card transition-transform duration-250 ease-soft"
        style={{
          width: `calc((100% - 2px) / ${options.length})`,
          transform: `translateX(${index * 100}%)`,
        }}
      />
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          lang={option.lang}
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className="relative flex h-10 min-w-10 items-center justify-center gap-1.5 rounded-[calc(var(--radius-control)-3px)] text-sm font-semibold text-fg-muted hover:text-fg aria-pressed:text-accent-fg"
        >
          {option.content}
        </button>
      ))}
    </div>
  );
}
