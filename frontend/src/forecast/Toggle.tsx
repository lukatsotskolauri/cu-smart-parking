interface Option<T> {
  value: T;
  label: string;
  disabled?: boolean;
}

/** A row of buttons of which one is pressed. */
export function Toggle<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: Option<T>[];
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          disabled={option.disabled}
          onClick={() => onChange(option.value)}
          className="min-h-11 rounded-control border border-line bg-surface-raised px-3 text-sm font-semibold hover:border-accent disabled:opacity-50 aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-accent-fg"
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
