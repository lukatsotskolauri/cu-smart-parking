import type { Campus } from '../api/parking';
import type { SpotRoute } from '../api/search';
import {
  SPOT_LENGTH,
  SPOT_WIDTH,
  boxOf,
  convexHull,
  fromPairs,
  isInside,
  type MapLot,
  type MapSpot,
  type MapZone,
  type Point,
} from './geometry';
import { GATE, LOT_CORNERS, PICTURE, STALLS, type Percent, type Stall } from './pictureLayout';

/** Turn, then move: meters stay meters. */
export interface Transform {
  cos: number;
  sin: number;
  x: number;
  y: number;
}

/** The campus data on the picture: map units are meters, the picture is stretched to fit. */
export interface Projection {
  /** Size of the picture in map units (meters). */
  width: number;
  height: number;
  /** Pixels of the picture per meter. */
  scale: number;
  /** For everything outside of the lots. */
  overall: Transform;
  /** The gate exactly where the picture shows it. */
  gate: { from: Point; to: Point };
  /** By the code of the lot. */
  lots: ReadonlyMap<string, Transform>;
}

export const apply = (t: Transform, { x, y }: Point): Point => ({
  x: t.cos * x - t.sin * y + t.x,
  y: t.sin * x + t.cos * y + t.y,
});

export const degreesOf = (t: Transform) => (Math.atan2(t.sin, t.cos) * 180) / Math.PI;

/**
 * The turn and move (and with `withScale` the scale) that bring `from` closest to `to` in the
 * least-squares sense: the solution of Umeyama (1991) in two dimensions.
 */
export function fit(from: Point[], to: Point[], withScale: boolean) {
  const n = from.length;
  const mean = (ps: Point[]) => ({
    x: ps.reduce((s, p) => s + p.x, 0) / n,
    y: ps.reduce((s, p) => s + p.y, 0) / n,
  });
  const [mf, mt] = [mean(from), mean(to)];
  let dot = 0;
  let cross = 0;
  let spread = 0;
  from.forEach((f, i) => {
    const [ax, ay] = [f.x - mf.x, f.y - mf.y];
    const [bx, by] = [to[i].x - mt.x, to[i].y - mt.y];
    dot += ax * bx + ay * by;
    cross += ax * by - ay * bx;
    spread += ax * ax + ay * ay;
  });
  const angle = Math.atan2(cross, dot);
  const scale = withScale && spread > 0 ? Math.hypot(dot, cross) / spread : 1;
  const [cos, sin] = [Math.cos(angle) * scale, Math.sin(angle) * scale];
  return {
    scale,
    transform: {
      cos,
      sin,
      x: mt.x - (cos * mf.x - sin * mf.y),
      y: mt.y - (sin * mf.x + cos * mf.y),
    },
  };
}

const pixels = ([x, y]: Percent): Point => ({
  x: (x / 100) * PICTURE.width,
  y: (y / 100) * PICTURE.height,
});

/** null if the campus has a lot without corners in `pictureLayout.ts`, or no gate. */
export function buildProjection(campus: Campus): Projection | null {
  const gate = campus.features.find((f) => f.kind === 'entrance')?.points[0];
  if (!gate || campus.lots.some((l) => !LOT_CORNERS[l.code])) return null;
  const pairs = campus.lots.map((lot) => ({
    code: lot.code,
    from: fromPairs(lot.outline),
    to: LOT_CORNERS[lot.code].map(pixels),
  }));
  if (pairs.some((p) => p.from.length !== p.to.length)) return null;

  // First the scale of the picture (pixels per meter), from everything together…
  const all = {
    from: [...pairs.flatMap((p) => p.from), { x: gate[0], y: gate[1] }],
    to: [...pairs.flatMap((p) => p.to), pixels(GATE)],
  };
  const { scale } = fit(all.from, all.to, true);
  const toMeters = (p: Point) => ({ x: p.x / scale, y: p.y / scale });
  // …then each part turned and moved onto the picture in meters, so nothing changes its size.
  const overall = fit(all.from, all.to.map(toMeters), false).transform;
  const lots = new Map(
    pairs.map((p) => [p.code, fit(p.from, p.to.map(toMeters), false).transform]),
  );
  return {
    width: PICTURE.width / scale,
    height: PICTURE.height / scale,
    scale,
    overall,
    lots,
    gate: { from: { x: gate[0], y: gate[1] }, to: toMeters(pixels(GATE)) },
  };
}

/** A place given in percent of the picture, in map units. */
const onPicture = ([x, y]: Percent, { width, height }: Projection): Point => ({
  x: (x / 100) * width,
  y: (y / 100) * height,
});

/** Readable spot angles, in (-90, 90]: a spot looks the same turned half around. */
const normalize = (degrees: number) => ((((degrees + 90) % 180) + 180) % 180) - 90 || 0;

/** The lots, their sections and spots where they are on the picture. */
export function projectLots(lots: MapLot[], projection: Projection): MapLot[] {
  return lots.map((mapLot) => {
    const t = projection.lots.get(mapLot.lot.code) ?? projection.overall;
    const turn = degreesOf(t);
    // The outline as the picture paints it; the fit only moves the data onto it.
    const corners = LOT_CORNERS[mapLot.lot.code];
    const outline =
      corners?.length === mapLot.outline.length
        ? corners.map((c) => onPicture(c, projection))
        : mapLot.outline.map((p) => apply(t, p));
    return {
      ...mapLot,
      outline,
      box: boxOf(outline),
      zones: mapLot.zones.map((zone) =>
        intoStalls(
          {
            ...zone,
            outline: zone.outline.map((p) => apply(t, p)),
            angle: normalize(zone.angle + turn),
            spots: zone.spots.map((spot) => ({ ...spot, ...apply(t, spot) })),
          },
          projection,
        ),
      ),
    };
  });
}

/** The number of a spot in its section: "W1-007" is 7. */
const numberOf = (spot: MapSpot) => Number(spot.code.split('-').pop()) || 0;

/**
 * The spots of a section in the stalls painted on the picture (`STALLS`), by their number: the
 * first spot in the first stall of the first row, and so on. Spots without a stall keep their
 * place; the outline of the section goes around its stalls.
 */
function intoStalls(zone: MapZone, projection: Projection): MapZone {
  const stalls = STALLS[zone.zone.code] ?? [];
  if (stalls.length === 0) return zone;
  const order = [...zone.spots].sort((a, b) => numberOf(a) - numberOf(b));
  const placed = new Map(
    order.slice(0, stalls.length).map((spot, i) => [spot.id, inStall(spot, stalls[i], projection)]),
  );
  const spots = zone.spots.map((spot) => placed.get(spot.id) ?? spot);
  return { ...zone, spots, outline: convexHull(spots.flatMap(cornersOf)) };
}

/** The spot in its painted stall: in the middle of it, turned like its lines, with its corners. */
function inStall(spot: MapSpot, stall: Stall, projection: Projection): MapSpot {
  const outline = stall.map((c) => onPicture(c, projection));
  const [a, b, c, d] = outline;
  // Along the painted lines: the mean of the two lines of the stall.
  const along = { x: b.x - a.x + c.x - d.x, y: b.y - a.y + c.y - d.y };
  return {
    ...spot,
    x: (a.x + b.x + c.x + d.x) / 4,
    y: (a.y + b.y + c.y + d.y) / 4,
    angle: normalize((Math.atan2(along.y, along.x) * 180) / Math.PI),
    outline,
  };
}

/** The corners of a spot: those of its stall, or of a spot of the usual size. */
function cornersOf(spot: MapSpot): Point[] {
  if (spot.outline) return spot.outline;
  const radians = ((spot.angle ?? 0) * Math.PI) / 180;
  const [cos, sin] = [Math.cos(radians), Math.sin(radians)];
  const [along, across] = [SPOT_LENGTH / 2, SPOT_WIDTH / 2];
  return [
    [along, across],
    [along, -across],
    [-along, -across],
    [-along, across],
  ].map(([a, b]) => ({ x: spot.x + a * cos - b * sin, y: spot.y + a * sin + b * cos }));
}

/**
 * A route: inside a lot it follows that lot, outside of them the whole campus. `lots` are those of
 * the API; `placed` the same on the picture, where the route ends in the stall of its spot.
 */
export function projectRoute(
  route: SpotRoute,
  lots: MapLot[],
  projection: Projection,
  placed: MapLot[] = [],
): SpotRoute {
  const place = (p: Point) => {
    const { from, to } = projection.gate;
    if (Math.hypot(p.x - from.x, p.y - from.y) < 1) return to;
    const lot = lots.find((l) => isInside(l.outline, p));
    return apply((lot && projection.lots.get(lot.lot.code)) ?? projection.overall, p);
  };
  const path = route.path.map((p) => ({ ...p, ...place(p) }));
  const spot = placed
    .flatMap((l) => l.zones.flatMap((z) => z.spots))
    .find((s) => s.id === route.spot_id);
  if (spot?.outline && path.length >= 2) {
    // In through the open end of the stall, the one nearer to where the route came from: the
    // middle of the line between the ends of its two painted lines, a little outside of it.
    const [a, b, c, d] = spot.outline;
    const ends = [
      [a, d],
      [b, c],
    ].map(([p, q]) => {
      const middle = { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 };
      const out = { x: middle.x - spot.x, y: middle.y - spot.y };
      const length = Math.hypot(out.x, out.y) || 1;
      return { x: middle.x + (out.x / length) * 1.5, y: middle.y + (out.y / length) * 1.5 };
    });
    const before = path[path.length - 2];
    const distance = (p: Point) => Math.hypot(p.x - before.x, p.y - before.y);
    const mouth = distance(ends[0]) <= distance(ends[1]) ? ends[0] : ends[1];
    path.splice(path.length - 1, 1, { ...path[path.length - 1], ...mouth });
    path.push({ ...path[path.length - 1], x: spot.x, y: spot.y });
  }
  return { ...route, path };
}

/** The campus as the map draws it: the gate where it is on the picture, the picture as bounds. */
export function projectCampus(campus: Campus, projection: Projection): Campus {
  return {
    ...campus,
    features: campus.features
      .filter((f) => f.kind === 'entrance')
      .map((f) => ({
        ...f,
        points: [[projection.gate.to.x, projection.gate.to.y] as [number, number]],
      })),
    bounds: [0, 0, projection.width, projection.height],
  };
}
