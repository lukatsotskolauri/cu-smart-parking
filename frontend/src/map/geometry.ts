import type { LiveStatuses } from '../api/live';
import type { Spot, SpotStatus, Zone, ZoneSpots } from '../api/parking';

/** "x1,y1 x2,y2 …" for an SVG polyline. */
export const toPoints = (points: Point[]) => points.map(({ x, y }) => `${x},${y}`).join(' ');

/** Size of a parking spot in meters. The API gives the center of each spot. */
export const SPOT_WIDTH = 2.5;
export const SPOT_LENGTH = 5;
/** Space above each zone for its name and load, in meters. */
export const LABEL_HEIGHT = 11;
const ZONE_PADDING = 1.5;

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Point {
  x: number;
  y: number;
}

export interface MapZone {
  zone: Zone;
  spots: Spot[];
  box: Box;
}

/** `live` statuses are newer than those in `zoneSpots`, and the counts follow from them. */
export function buildMapZones(
  zones: Zone[],
  zoneSpots: ZoneSpots[],
  live: LiveStatuses | null,
): MapZone[] {
  const spotsByZone = new Map(zoneSpots.map((z) => [z.zone_id, z.spots]));
  return zones.flatMap((zone) => {
    const spots = (spotsByZone.get(zone.id) ?? []).map((spot) => {
      const now = live?.get(spot.id) ?? spot;
      const isSame = now.status === spot.status && now.leaving_at === spot.leaving_at;
      return isSame ? spot : { ...spot, status: now.status, leaving_at: now.leaving_at };
    });
    if (spots.length === 0) return [];
    const count = (status: SpotStatus) => spots.filter((s) => s.status === status).length;
    const leaving = count('leaving_soon');
    const counts = {
      total: spots.length,
      free: count('free'),
      booked: count('booked'),
      occupied: count('occupied') + leaving,
      leaving_soon: leaving,
    };
    const xs = spots.map((s) => s.x);
    const ys = spots.map((s) => s.y);
    const left = Math.min(...xs) - SPOT_WIDTH / 2 - ZONE_PADDING;
    const top = Math.min(...ys) - SPOT_LENGTH / 2 - ZONE_PADDING;
    const right = Math.max(...xs) + SPOT_WIDTH / 2 + ZONE_PADDING;
    const bottom = Math.max(...ys) + SPOT_LENGTH / 2 + ZONE_PADDING;
    const box = { x: left, y: top, width: right - left, height: bottom - top };
    return [{ zone: { ...zone, ...counts }, spots, box }];
  });
}

/** The zone together with its label. */
export const withLabel = ({ x, y, width, height }: Box): Box => ({
  x,
  y: y - LABEL_HEIGHT,
  width,
  height: height + LABEL_HEIGHT,
});

export function surround(boxes: Box[], margin: number): Box {
  if (boxes.length === 0) return { x: 0, y: 0, width: 1, height: 1 };
  const x = Math.min(...boxes.map((b) => b.x)) - margin;
  const y = Math.min(...boxes.map((b) => b.y)) - margin;
  return {
    x,
    y,
    width: Math.max(...boxes.map((b) => b.x + b.width)) + margin - x,
    height: Math.max(...boxes.map((b) => b.y + b.height)) + margin - y,
  };
}

const contains = (box: Box, { x, y }: Point) =>
  x >= box.x && x <= box.x + box.width && y >= box.y && y <= box.y + box.height;

export const zoneAt = (zones: MapZone[], point: Point) =>
  zones.find(({ box }) => contains(withLabel(box), point));

export const spotAt = (zones: MapZone[], point: Point) =>
  zoneAt(zones, point)?.spots.find(
    (s) => Math.abs(s.x - point.x) <= SPOT_WIDTH / 2 && Math.abs(s.y - point.y) <= SPOT_LENGTH / 2,
  );
