import type { SpotStatus } from '../api/parking';

export const STATUSES: SpotStatus[] = ['free', 'booked', 'occupied', 'leaving_soon'];

interface StatusStyle {
  fill: string;
  text: string;
  /** Filled, with the foreground of the pair on it. */
  badge: string;
  /** For chips: the pale background and the dot on it. */
  tint: string;
  dot: string;
}

/** Class names are written out in full so that Tailwind finds them. */
export const STATUS_STYLE: Record<SpotStatus, StatusStyle> = {
  free: {
    fill: 'fill-status-free',
    text: 'text-status-free-fg',
    badge: 'bg-status-free text-status-free-fg',
    tint: 'bg-status-free/15',
    dot: 'bg-status-free',
  },
  booked: {
    // Yellow and cyan need an outline to stand out on a light background.
    fill: 'fill-status-booked stroke-status-booked-fg',
    text: 'text-status-booked-fg',
    badge: 'bg-status-booked text-status-booked-fg',
    tint: 'bg-status-booked/25',
    dot: 'bg-status-booked ring-1 ring-status-booked-fg/50',
  },
  occupied: {
    fill: 'fill-status-occupied',
    text: 'text-status-occupied-fg',
    badge: 'bg-status-occupied text-status-occupied-fg',
    tint: 'bg-status-occupied/15',
    dot: 'bg-status-occupied',
  },
  leaving_soon: {
    fill: 'fill-status-predicted stroke-status-predicted-fg',
    text: 'text-status-predicted-fg',
    badge: 'bg-status-predicted text-status-predicted-fg',
    tint: 'bg-status-predicted/20',
    dot: 'bg-status-predicted ring-1 ring-status-predicted-fg/50',
  },
};

export type LoadLevel = 'low' | 'medium' | 'high';

/** Up to half full is easy, above 85% hard: the same thresholds as the search penalty. */
export const loadLevel = (percent: number): LoadLevel =>
  percent < 50 ? 'low' : percent <= 85 ? 'medium' : 'high';

/** Lots by their load: the shape on the overview map, the progress ring, and a bar. */
export const LOAD_STYLE: Record<LoadLevel, { shape: string; ring: string; bar: string }> = {
  low: {
    shape: 'fill-status-free/45 stroke-status-free',
    ring: 'stroke-status-free',
    bar: 'bg-status-free',
  },
  medium: {
    shape: 'fill-status-booked/55 stroke-status-booked-fg/60',
    ring: 'stroke-status-booked',
    bar: 'bg-status-booked',
  },
  high: {
    shape: 'fill-status-occupied/45 stroke-status-occupied',
    ring: 'stroke-status-occupied',
    bar: 'bg-status-occupied',
  },
};
