import type { Spot, Zone, ZoneSpots } from '../api/parking';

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

export function buildMapZones(zones: Zone[], zoneSpots: ZoneSpots[]): MapZone[] {
  const spotsByZone = new Map(zoneSpots.map((z) => [z.zone_id, z.spots]));
  return zones.flatMap((zone) => {
    const spots = spotsByZone.get(zone.id) ?? [];
    if (spots.length === 0) return [];
    const xs = spots.map((s) => s.x);
    const ys = spots.map((s) => s.y);
    const left = Math.min(...xs) - SPOT_WIDTH / 2 - ZONE_PADDING;
    const top = Math.min(...ys) - SPOT_LENGTH / 2 - ZONE_PADDING;
    const right = Math.max(...xs) + SPOT_WIDTH / 2 + ZONE_PADDING;
    const bottom = Math.max(...ys) + SPOT_LENGTH / 2 + ZONE_PADDING;
    return [{ zone, spots, box: { x: left, y: top, width: right - left, height: bottom - top } }];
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
