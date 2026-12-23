import type { SpotStatus } from '../api/parking';

export const STATUSES: SpotStatus[] = ['free', 'booked', 'occupied', 'leaving_soon'];

/** Class names are written out in full so that Tailwind finds them. */
export const STATUS_STYLE: Record<SpotStatus, { fill: string; text: string; badge: string }> = {
  free: {
    fill: 'fill-status-free',
    text: 'text-status-free-fg',
    badge: 'bg-status-free text-status-free-fg',
  },
  booked: {
    // Yellow needs an outline to stand out on the light background.
    fill: 'fill-status-booked stroke-status-booked-fg',
    text: 'text-status-booked-fg',
    badge: 'bg-status-booked text-status-booked-fg',
  },
  occupied: {
    fill: 'fill-status-occupied',
    text: 'text-status-occupied-fg',
    badge: 'bg-status-occupied text-status-occupied-fg',
  },
  leaving_soon: {
    fill: 'fill-status-predicted',
    text: 'text-status-predicted-fg',
    badge: 'bg-status-predicted text-status-predicted-fg',
  },
};

export type LoadLevel = 'low' | 'medium' | 'high';

/** Up to half full is easy, above 85% hard: the same thresholds as the search penalty. */
export const loadLevel = (percent: number): LoadLevel =>
  percent < 50 ? 'low' : percent <= 85 ? 'medium' : 'high';

/** Lots on the overview map: the shape, and the label with its text (a fill/fg pair). */
export const LOAD_STYLE: Record<LoadLevel, { shape: string; label: string; text: string }> = {
  low: {
    shape: 'fill-status-free/45 stroke-status-free',
    label: 'fill-status-free stroke-status-free-fg/40',
    text: 'fill-status-free-fg',
  },
  medium: {
    shape: 'fill-status-booked/55 stroke-status-booked-fg/60',
    label: 'fill-status-booked stroke-status-booked-fg/40',
    text: 'fill-status-booked-fg',
  },
  high: {
    shape: 'fill-status-occupied/45 stroke-status-occupied',
    label: 'fill-status-occupied stroke-status-occupied-fg/40',
    text: 'fill-status-occupied-fg',
  },
};
