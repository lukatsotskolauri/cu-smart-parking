import type { LiveStatuses } from '../api/live';
import type { Lot, Points, Spot, SpotStatus, Zone, ZoneSpots } from '../api/parking';

/** "x1,y1 x2,y2 …" for an SVG polyline. */
export const toPoints = (points: Point[]) => points.map(({ x, y }) => `${x},${y}`).join(' ');

export const fromPairs = (points: Points): Point[] => points.map(([x, y]) => ({ x, y }));

/** Size of a parking spot in meters. The API gives the center of each spot. */
export const SPOT_WIDTH = 2.5;
export const SPOT_LENGTH = 5;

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

/**
 * A spot where the map draws it: `angle` (degrees) only if it differs from its section's, and
 * `outline` when it fills a stall painted in the picture (its four corners).
 */
export interface MapSpot extends Spot {
  angle?: number;
  outline?: Point[];
}

export interface MapZone {
  zone: Zone;
  spots: MapSpot[];
  outline: Point[];
  /** Spots stand across the aisle: their long side turned by this many degrees from x. */
  angle: number;
}

export interface MapLot {
  lot: Lot;
  zones: MapZone[];
  outline: Point[];
  box: Box;
}

type Counts = Pick<Zone, 'total' | 'free' | 'booked' | 'occupied' | 'leaving_soon'>;

function countsOf(spots: Spot[]): Counts {
  const count = (status: SpotStatus) => spots.filter((s) => s.status === status).length;
  const leaving = count('leaving_soon');
  return {
    total: spots.length,
    free: count('free'),
    booked: count('booked'),
    occupied: count('occupied') + leaving,
    leaving_soon: leaving,
  };
}

/** Degrees of the long side of a spot: across the first edge of the outline (the aisle). */
function spotAngle(outline: Point[]): number {
  if (outline.length < 2) return 90;
  const [a, b] = outline;
  const degrees = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI + 90;
  // A spot looks the same turned half around; keep the angle readable, in (-90, 90].
  return ((((degrees + 90) % 180) + 180) % 180) - 90 || 0;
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
    const outline = fromPairs(zone.outline);
    return [{ zone: { ...zone, ...countsOf(spots) }, spots, outline, angle: spotAngle(outline) }];
  });
}

/** The lots with the live counts of their sections. */
export function buildMapLots(lots: Lot[], zones: MapZone[]): MapLot[] {
  return lots.flatMap((lot) => {
    const own = zones.filter((z) => z.zone.lot_id === lot.id);
    if (own.length === 0) return [];
    const outline = fromPairs(lot.outline);
    const counts = countsOf(own.flatMap((z) => z.spots));
    return [{ lot: { ...lot, ...counts }, zones: own, outline, box: boxOf(outline) }];
  });
}

export function boxOf(points: Point[]): Box {
  if (points.length === 0) return { x: 0, y: 0, width: 1, height: 1 };
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const [x, y] = [Math.min(...xs), Math.min(...ys)];
  return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
}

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

/** The center of the area of a polygon, where its label goes. */
export function centroid(points: Point[]): Point {
  let area = 0;
  let cx = 0;
  let cy = 0;
  points.forEach((a, i) => {
    const b = points[(i + 1) % points.length];
    const cross = a.x * b.y - b.x * a.y;
    area += cross;
    cx += (a.x + b.x) * cross;
    cy += (a.y + b.y) * cross;
  });
  if (Math.abs(area) < 1e-9) {
    const box = boxOf(points);
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  }
  return { x: cx / (3 * area), y: cy / (3 * area) };
}

export function isInside(polygon: Point[], { x, y }: Point): boolean {
  let inside = false;
  polygon.forEach((a, i) => {
    const b = polygon[(i + 1) % polygon.length];
    if (a.y > y !== b.y > y && x < a.x + ((y - a.y) * (b.x - a.x)) / (b.y - a.y)) {
      inside = !inside;
    }
  });
  return inside;
}

/** Lots are drawn a little roughly; a tap just outside of one still counts. */
export const lotAt = (lots: MapLot[], point: Point) =>
  lots.find((l) => isInside(l.outline, point)) ??
  lots.find(({ box }) => isInside(cornersOf(surround([box], 4)), point));

const cornersOf = ({ x, y, width, height }: Box): Point[] => [
  { x, y },
  { x: x + width, y },
  { x: x + width, y: y + height },
  { x, y: y + height },
];

/** Is the point on the spot, which is turned by `angle` degrees? */
function isOnSpot(spot: MapSpot, angle: number, point: Point): boolean {
  if (spot.outline) return isInside(spot.outline, point);
  const radians = (-(spot.angle ?? angle) * Math.PI) / 180;
  const [dx, dy] = [point.x - spot.x, point.y - spot.y];
  const along = dx * Math.cos(radians) - dy * Math.sin(radians);
  const across = dx * Math.sin(radians) + dy * Math.cos(radians);
  return Math.abs(along) <= SPOT_LENGTH / 2 && Math.abs(across) <= SPOT_WIDTH / 2;
}

export function spotAt(zones: MapZone[], point: Point): Spot | undefined {
  for (const zone of zones) {
    const spot = zone.spots.find((s) => isOnSpot(s, zone.angle, point));
    if (spot) return spot;
  }
  return undefined;
}

/** The smallest convex polygon around the points (Andrew's monotone chain), clockwise on screen. */
export function convexHull(points: Point[]): Point[] {
  const sorted = [...points].sort((a, b) => a.x - b.x || a.y - b.y);
  if (sorted.length < 3) return sorted;
  const cross = (o: Point, a: Point, b: Point) =>
    (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
  const half = (ps: Point[]) => {
    const chain: Point[] = [];
    for (const p of ps) {
      while (chain.length >= 2 && cross(chain[chain.length - 2], chain[chain.length - 1], p) <= 0)
        chain.pop();
      chain.push(p);
    }
    return chain.slice(0, -1);
  };
  return [...half(sorted), ...half([...sorted].reverse())];
}
