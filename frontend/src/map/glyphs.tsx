import type { SpotStatus, SpotType } from '../api/parking';

/** Symbols repeat what the colors say, for drivers who cannot tell the colors apart. */
const STATUS_PATHS: Record<SpotStatus, string> = {
  free: 'm5 13 5 5 9-12', // check mark
  booked: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-14v5l3 2', // clock
  occupied: 'M4 17v-5l2-6h12l2 6v5H4Zm0-5h16M7 17v2m10-2v2', // car
  leaving_soon: 'M4 12h15m-6-6 6 6-6 6', // arrow
};

const TYPE_PATHS: Record<SpotType, string | null> = {
  regular: null,
  vip: 'M4 18 3 7l5 4 4-7 4 7 5-4-1 11H4Z', // crown
  disabled: 'M10 4h.01M10 8v6h6l3 6M10 11h5M8 11.5a5 5 0 1 0 6 7', // wheelchair
  staff: 'M4 8h16v11H4V8Zm5 0V5h6v3M4 13h16', // briefcase
  ev: 'M13 3 5 14h6l-1 7 8-11h-6l1-7Z', // lightning
};

interface Place {
  x?: number;
  y?: number;
  size: number | string;
}

function Glyph({ path, size, ...place }: Place & { path: string }) {
  return (
    <svg
      {...place}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      className="shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.6}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  );
}

export const StatusGlyph = ({ status, ...place }: Place & { status: SpotStatus }) => (
  <Glyph path={STATUS_PATHS[status]} {...place} />
);

export function TypeGlyph({ type, ...place }: Place & { type: SpotType }) {
  const path = TYPE_PATHS[type];
  return path && <Glyph path={path} {...place} />;
}

/** The crown in the VIP color, for lists and panels (on the map it sits on the status color). */
export const VipMark = ({ size }: { size: string }) => (
  <span className="text-vip">
    <TypeGlyph type="vip" size={size} />
  </span>
);
