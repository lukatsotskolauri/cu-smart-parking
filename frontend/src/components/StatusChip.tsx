import type { ReactNode } from 'react';
import type { SpotStatus } from '../api/parking';
import { STATUS_STYLE } from '../map/status';

/** A colored dot and a label. Without a status the dot is grey: nothing is parked or waiting. */
export function StatusChip({
  status,
  live = false,
  children,
}: {
  status?: SpotStatus | null;
  /** Announces changes to screen readers. */
  live?: boolean;
  children: ReactNode;
}) {
  const style = status ? STATUS_STYLE[status] : null;
  return (
    <span
      role={live ? 'status' : undefined}
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold text-fg ${style?.tint ?? 'bg-line/60'}`}
    >
      <span
        aria-hidden="true"
        className={`size-2 shrink-0 rounded-full ${style?.dot ?? 'bg-fg-muted'}`}
      />
      {children}
    </span>
  );
}
