import type { SpotStatus, SpotType } from '../api/parking';
import { Icon, type IconName } from '../components/Icon';

/** Symbols repeat what the colors say, for drivers who cannot tell the colors apart. */
const STATUS_ICONS: Record<SpotStatus, IconName> = {
  free: 'check',
  booked: 'clock',
  occupied: 'car',
  leaving_soon: 'arrow',
};

const TYPE_ICONS: Record<SpotType, IconName | null> = {
  regular: null,
  vip: 'crown',
  disabled: 'accessible',
  staff: 'briefcase',
  ev: 'charging',
};

interface Place {
  x?: number;
  y?: number;
  size: number | string;
}

export const StatusGlyph = ({ status, ...place }: Place & { status: SpotStatus }) => (
  <Icon name={STATUS_ICONS[status]} className="" {...place} />
);

export function TypeGlyph({ type, ...place }: Place & { type: SpotType }) {
  const name = TYPE_ICONS[type];
  return name && <Icon name={name} className="" {...place} />;
}

/** The crown in the VIP color, for lists and panels (on the map it sits on the status color). */
export const VipMark = ({ size }: { size: number | string }) => (
  <span className="text-vip">
    <TypeGlyph type="vip" size={size} />
  </span>
);
