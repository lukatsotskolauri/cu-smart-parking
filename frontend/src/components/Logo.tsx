import logo from '../assets/cu-logo.svg';

/** The emblem of the university. Decorative: the name of the app stands next to it. */
export function Logo({ className = 'h-9' }: { className?: string }) {
  return (
    <img
      src={logo}
      alt=""
      className={`aspect-[136/107] w-auto shrink-0 rounded-chip ${className}`}
    />
  );
}
