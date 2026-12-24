/** A check mark that draws itself in a green disc. Decorative: the text beside it says what worked. */
export function SuccessCheck({ className = 'size-10' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`shrink-0 animate-pop ${className}`}>
      <circle cx={12} cy={12} r={11} className="fill-status-free" />
      <path
        d="m7 12.5 3.4 3.4L17 9"
        pathLength={1}
        strokeDasharray={1}
        fill="none"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
        className="animate-check stroke-status-free-fg"
      />
    </svg>
  );
}
