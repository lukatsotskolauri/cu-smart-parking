import { describe, expect, it } from 'vitest';
import type { Lot, SpotStatus, SpotType, Zone } from '../api/parking';
import { NO_FILTERS, arrange, type Filters, type Known, type Sort } from './arrange';
import type { MapLot, MapSpot } from './geometry';

const spot = (
  id: number,
  code: string,
  walk_m: number,
  type: SpotType = 'regular',
  status: SpotStatus = 'free',
): MapSpot => ({ id, code, type, status, walk_m, x: 0, y: 0, leaving_at: null });

const lot = (code: string, sections: Record<string, MapSpot[]>): MapLot => ({
  lot: { id: code.charCodeAt(0), code } as Lot,
  outline: [],
  box: { x: 0, y: 0, width: 1, height: 1 },
  zones: Object.entries(sections).map(([name, spots]) => ({
    zone: { id: spots[0].id * 100, code: name } as Zone,
    spots,
    outline: [],
    angle: 0,
  })),
});

const LOTS = [
  lot('W', {
    W1: [spot(1, 'W1-001', 80), spot(2, 'W1-002', 60, 'vip')],
    W2: [spot(3, 'W2-001', 40, 'regular', 'occupied')],
  }),
  lot('C', { C1: [spot(4, 'C1-001', 50, 'ev'), spot(5, 'C1-002', 55)] }),
];
const PRICES: Partial<Record<SpotType, string>> = { regular: '2.00', vip: '10.00', ev: '1.50' };
const CHANCES: Record<number, number> = { 1: 95, 2: 0, 5: 70 };
const KNOWN: Known = { price: (s) => PRICES[s.type], chance: (s) => CHANCES[s.id] };

const codes = (filters: Partial<Filters>, sort: Sort = 'nearest', known = KNOWN) =>
  arrange(LOTS, { ...NO_FILTERS, ...filters }, sort, known).map((g) =>
    g.sections.map((s) => s.spots.map((x) => x.code)),
  );

describe('arrange', () => {
  it('puts the nearest spot first, with its section and lot', () => {
    expect(codes({})).toEqual([[['W2-001'], ['W1-002', 'W1-001']], [['C1-001', 'C1-002']]]);
  });

  it('compares prices as numbers', () => {
    expect(codes({}, 'cheapest')).toEqual([
      [['C1-001', 'C1-002']],
      [['W2-001'], ['W1-001', 'W1-002']],
    ]);
  });

  it('puts unknown chances last', () => {
    expect(codes({}, 'likely')).toEqual([
      [['W1-001', 'W1-002'], ['W2-001']],
      [['C1-002', 'C1-001']],
    ]);
  });

  it('falls back to the distance while no price is known', () => {
    const unknown = { price: () => undefined, chance: () => undefined };
    expect(codes({}, 'cheapest', unknown)).toEqual(codes({}));
  });

  it('finds codes however they are typed', () => {
    for (const search of ['W1-002', 'w1002', 'w1 002']) {
      expect(codes({ search })).toEqual([[['W1-002']]]);
    }
  });

  it('combines the filters, and leaves out empty groups', () => {
    expect(codes({ statuses: ['free'], types: ['regular', 'ev'] })).toEqual([
      [['C1-001', 'C1-002']],
      [['W1-001']],
    ]);
    expect(codes({ lots: ['C'], types: ['vip'] })).toEqual([]);
  });
});
