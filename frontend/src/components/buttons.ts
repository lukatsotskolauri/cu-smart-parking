const BASE =
  'btn flex min-h-11 items-center justify-center gap-2 rounded-control px-4 py-1.5 text-center font-bold disabled:opacity-60';

export const PRIMARY_BUTTON = `${BASE} bg-accent text-accent-fg shadow-card hover:bg-accent-strong`;
export const SECONDARY_BUTTON = `${BASE} border border-line bg-surface-raised hover:border-accent hover:bg-accent-soft hover:text-accent-soft-fg`;
/** Beside other controls: in tables, lists and the clock. */
export const SMALL_BUTTON =
  'btn min-h-11 rounded-control border border-line px-3 text-sm font-semibold hover:border-accent hover:bg-accent-soft hover:text-accent-soft-fg disabled:opacity-60';
/** Only an icon. */
export const ICON_BUTTON =
  'flex size-11 shrink-0 items-center justify-center rounded-control hover:bg-accent-soft hover:text-accent-soft-fg';
