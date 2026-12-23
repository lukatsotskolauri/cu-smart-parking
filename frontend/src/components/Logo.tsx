/** Decorative: the name of the app stands next to it. */
export function Logo({ className = 'size-9' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={`shrink-0 ${className}`}>
      <rect width="32" height="32" rx="8" className="fill-accent" />
      <path
        d="M12 25V7h6a5.5 5.5 0 0 1 0 11h-6"
        fill="none"
        strokeWidth="3.5"
        strokeLinejoin="round"
        className="stroke-accent-fg"
      />
    </svg>
  );
}
