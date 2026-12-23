import { useEffect, useRef, useState, type ReactNode } from 'react';

interface Props {
  label: string;
  button: ReactNode;
  buttonClassName: string;
  /** Receives a function that closes the popover. */
  children: (close: () => void) => ReactNode;
}

/** A button in the top bar that opens a small panel below it. */
export function Popover({ label, button, buttonClassName, children }: Props) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="sm:relative">
      <button
        ref={trigger}
        type="button"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={buttonClassName}
      >
        {button}
      </button>
      {open && (
        <div className="absolute inset-x-2 top-full z-30 mt-1 rounded-xl border border-line bg-surface-raised p-4 shadow-xl sm:inset-x-auto sm:right-0 sm:w-80">
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}
