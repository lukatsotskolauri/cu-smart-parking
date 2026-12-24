import type { Spot, SpotStatus, SpotType, Zone } from '../api/parking';
import type { Money } from '../api/payments';
import type { MapLot, MapSpot } from './geometry';

export const SORTS = ['nearest', 'cheapest', 'likely'] as const;
export type Sort = (typeof SORTS)[number];

/** An empty group of filters lets everything through. */
export interface Filters {
  search: string;
  statuses: SpotStatus[];
  types: SpotType[];
  /** Codes of the lots. */
  lots: string[];
}

export const NO_FILTERS: Filters = { search: '', statuses: [], types: [], lots: [] };

export interface LotGroup {
  mapLot: MapLot;
  sections: { zone: Zone; spots: MapSpot[] }[];
}

/** What the order needs besides the spot; unknown values go last. */
export interface Known {
  price: (spot: Spot) => Money | undefined;
  /** In percent. */
  chance: (spot: Spot) => number | undefined;
}

/** "W1-007", "w1 007" and "w1007" are the same. */
const plain = (code: string) => code.toLowerCase().replace(/[\s-]/g, '');

const allows = <T>(chosen: T[], value: T) => chosen.length === 0 || chosen.includes(value);

/** The spots that match, by lot and section. The group with the best spot comes first. */
export function arrange(lots: MapLot[], filters: Filters, sort: Sort, known: Known): LotGroup[] {
  const search = plain(filters.search);
  const rank = (spot: Spot): number => {
    if (sort === 'cheapest') return Number(known.price(spot) ?? Infinity);
    if (sort === 'likely') return -(known.chance(spot) ?? -1);
    return spot.walk_m;
  };
  const compare = (a: Spot, b: Spot) =>
    // Two unknown prices are equal, and Infinity - Infinity is not a number.
    (rank(a) === rank(b) ? 0 : rank(a) - rank(b)) ||
    a.walk_m - b.walk_m ||
    a.code.localeCompare(b.code);

  return lots
    .filter(({ lot }) => allows(filters.lots, lot.code))
    .map((mapLot) => ({
      mapLot,
      sections: mapLot.zones
        .map(({ zone, spots }) => ({
          zone,
          spots: spots
            .filter(
              (s) =>
                plain(s.code).includes(search) &&
                allows(filters.statuses, s.status) &&
                allows(filters.types, s.type),
            )
            .sort(compare),
        }))
        .filter(({ spots }) => spots.length > 0)
        .sort((a, b) => compare(a.spots[0], b.spots[0])),
    }))
    .filter(({ sections }) => sections.length > 0)
    .sort((a, b) => compare(a.sections[0].spots[0], b.sections[0].spots[0]));
}
