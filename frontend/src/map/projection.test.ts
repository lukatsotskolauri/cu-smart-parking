import { describe, expect, it } from 'vitest';
import type { Lot, Spot, Zone } from '../api/parking';
import { isInside, spotAt, type MapLot } from './geometry';
import { apply, degreesOf, fit, projectLots, projectRoute, type Projection } from './projection';
import { LOT_CORNERS, STALLS, type Stall } from './pictureLayout';

const square = [
  { x: 0, y: 0 },
  { x: 10, y: 0 },
  { x: 10, y: 4 },
  { x: 0, y: 4 },
];

describe('fit', () => {
  it('finds a turn, a move and a scale exactly', () => {
    const turned = square.map(({ x, y }) => ({ x: 3 * -y + 50, y: 3 * x + 20 })); // 90°, ×3
    const { scale, transform } = fit(square, turned, true);
    expect(scale).toBeCloseTo(3);
    expect(degreesOf(transform)).toBeCloseTo(90);
    square.forEach((p, i) => {
      expect(apply(transform, p).x).toBeCloseTo(turned[i].x);
      expect(apply(transform, p).y).toBeCloseTo(turned[i].y);
    });
  });

  it('keeps meters without a scale, so spots keep their size', () => {
    const bigger = square.map(({ x, y }) => ({ x: 2 * x + 7, y: 2 * y - 1 }));
    const { scale, transform } = fit(square, bigger, false);
    expect(scale).toBe(1);
    const [a, b] = [apply(transform, square[0]), apply(transform, square[1])];
    expect(Math.hypot(b.x - a.x, b.y - a.y)).toBeCloseTo(10);
  });
});

describe('the layout of the picture', () => {
  it('has four corners in percent for each lot', () => {
    expect(Object.keys(LOT_CORNERS).sort()).toEqual(['C', 'NE', 'W']);
    for (const corners of Object.values(LOT_CORNERS)) {
      expect(corners).toHaveLength(4);
      for (const [x, y] of corners) {
        expect(x).toBeGreaterThanOrEqual(0);
        expect(x).toBeLessThanOrEqual(100);
        expect(y).toBeGreaterThanOrEqual(0);
        expect(y).toBeLessThanOrEqual(100);
      }
    }
  });
});

describe('the stalls painted on the picture', () => {
  it('have room for every spot of each section', () => {
    const counts = Object.fromEntries(
      Object.entries(STALLS).map(([code, stalls]) => [code, stalls.length]),
    );
    // As many as the mock data source has (backend/app/datasources/mock/config.py).
    expect(counts).toEqual({ W1: 25, W2: 27, C1: 14, NE1: 33, NE2: 33 });
  });

  // In pixels of the picture.
  const pixels = (stall: Stall) => stall.map(([x, y]) => ({ x: x * 11.52, y: y * 8.64 }));
  const area = (ps: { x: number; y: number }[]) =>
    Math.abs(
      ps.reduce((sum, a, i) => {
        const b = ps[(i + 1) % ps.length];
        return sum + a.x * b.y - b.x * a.y;
      }, 0),
    ) / 2;
  const all = Object.values(STALLS).flat().map(pixels);

  // About 2.4 × 5 m at 4.3 pixels per meter; the short rows by the islands are smaller.
  it('are the size of a stall', () => {
    for (const stall of all) {
      expect(area(stall)).toBeGreaterThan(120);
      expect(area(stall)).toBeLessThan(320);
    }
  });

  it('do not overlap: no stall has the middle of another one inside of it', () => {
    const middle = (ps: { x: number; y: number }[]) => ({
      x: ps.reduce((s, p) => s + p.x, 0) / 4,
      y: ps.reduce((s, p) => s + p.y, 0) / 4,
    });
    all.forEach((stall, i) => {
      all.forEach((other, j) => {
        if (i !== j) expect(isInside(other, middle(stall))).toBe(false);
      });
    });
  });

  // About the scale of the real picture: 4.32 pixels per meter; lots neither turned nor moved.
  const same = { cos: 1, sin: 0, x: 0, y: 0 };
  const projection: Projection = {
    width: 1152 / 4.32,
    height: 864 / 4.32,
    scale: 4.32,
    overall: same,
    gate: { from: { x: -100, y: -100 }, to: { x: -100, y: -100 } },
    lots: new Map([['W', same]]),
  };
  const spots = Array.from({ length: 20 }, (_, i) => ({
    id: 100 + i,
    code: `W1-${String(20 - i).padStart(3, '0')}`, // in reverse: the order comes from the number
    x: 0,
    y: 0,
  })) as Spot[];
  const lot: MapLot = {
    lot: { id: 1, code: 'W' } as Lot,
    zones: [{ zone: { id: 1, code: 'W1' } as Zone, spots, outline: [], angle: 0 }],
    outline: [],
    box: { x: 0, y: 0, width: 1, height: 1 },
  };
  const [placed] = projectLots([lot], projection);
  const zone = placed.zones[0];
  const first = zone.spots.find((s) => s.code === 'W1-001')!;
  it('puts spot 1 into the first stall, with its corners and turned like its painted lines', () => {
    const corners = STALLS.W1[0].map(([x, y]) => ({
      x: (x / 100) * projection.width,
      y: (y / 100) * projection.height,
    }));
    corners.forEach((c, i) => {
      expect(first.outline?.[i].x).toBeCloseTo(c.x);
      expect(first.outline?.[i].y).toBeCloseTo(c.y);
    });
    expect(first.x).toBeCloseTo(corners.reduce((s, c) => s + c.x, 0) / 4);
    // The two sides of the West lot slant opposite ways.
    expect(first.angle).toBeGreaterThan(20);
    expect(first.angle).toBeLessThan(40);
    const twelfth = zone.spots.find((s) => s.code === 'W1-012')!;
    expect(twelfth.angle).toBeGreaterThan(-40);
    expect(twelfth.angle).toBeLessThan(-20);
  });

  it('gives every spot its own stall, and a tap on a stall finds its spot', () => {
    const places = new Set(zone.spots.map((s) => `${s.x.toFixed(2)},${s.y.toFixed(2)}`));
    expect(places.size).toBe(20);
    expect(spotAt(placed.zones, { x: first.x + 0.5, y: first.y })?.id).toBe(first.id);
    // Just outside of its corner, in no stall at all.
    const [corner] = first.outline!;
    const out = {
      x: corner.x + (corner.x - first.x) * 0.2,
      y: corner.y + (corner.y - first.y) * 0.2,
    };
    expect(spotAt(placed.zones, out)).toBeUndefined();
    expect(zone.outline.length).toBeGreaterThanOrEqual(3);
  });

  it('ends a route in the stall of its spot', () => {
    const route = {
      spot_id: first.id,
      path: [
        { x: 40, y: 40 },
        { x: 41, y: 42 },
      ],
    } as Parameters<typeof projectRoute>[0];
    const path = projectRoute(route, [lot], projection, [placed]).path;
    expect(path.at(-1)).toMatchObject({ x: first.x, y: first.y });
    expect(path).toHaveLength(3);
  });
});
