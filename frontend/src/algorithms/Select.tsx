interface Props<T> {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}

/** A labelled choice between a few values of any type. */
export function Select<T>({ label, value, options, onChange }: Props<T>) {
  return (
    <label className="grid min-w-0 gap-1 text-sm">
      {label}
      <select
        value={options.findIndex((o) => o.value === value)}
        onChange={(e) => onChange(options[Number(e.target.value)].value)}
        className="h-11 w-full min-w-0 rounded-lg border border-line bg-surface px-2 text-base md:text-sm"
      >
        {options.map((option, index) => (
          <option key={index} value={index}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
