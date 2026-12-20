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
