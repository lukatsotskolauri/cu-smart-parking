import { useQueries, useQuery, type UseQueryResult } from '@tanstack/react-query';
import { apiGet } from './client';

export type SpotType = 'regular' | 'vip' | 'disabled' | 'staff' | 'ev';
export type SpotStatus = 'free' | 'booked' | 'occupied' | 'leaving_soon';

/** Campus coordinates in meters: x grows to the east, y to the south. */
export type Points = [number, number][];

/** A section of a lot: one aisle with its rows of spots. */
export interface Zone {
  id: number;
  lot_id: number | null;
  code: string;
  name_ka: string;
  name_en: string;
  x: number;
  y: number;
  entrance_distance_m: number;
  /** Around the aisle and its spots; the first edge runs along the aisle. */
  outline: Points;
  total: number;
  free: number;
  booked: number;
  occupied: number;
  leaving_soon: number;
}

export interface Lot extends Omit<Zone, 'lot_id' | 'x' | 'y'> {
  zone_ids: number[];
}

export type CampusFeatureKind = 'road' | 'street' | 'building' | 'entrance';

export interface CampusFeature {
  kind: CampusFeatureKind;
  code: string;
  name_ka: string;
  name_en: string;
  /** A polygon for buildings, a line for roads, one point for the entrance. */
  points: Points;
  width_m: number | null;
}

export interface Campus {
  lots: Lot[];
  features: CampusFeature[];
  /** [min x, min y, max x, max y] */
  bounds: [number, number, number, number];
}

export interface Spot {
  id: number;
  code: string;
  type: SpotType;
  x: number;
  y: number;
  /** Walking distance to the main building. */
  walk_m: number;
  status: SpotStatus;
  /** Only while the status is leaving_soon. */
  leaving_at: string | null;
}

export interface ZoneSpots {
  zone_id: number;
  at: string;
  spots: Spot[];
}

/** Without a live connection the map falls back to asking regularly. */
const refresh = (isLive: boolean) => ({
  refetchInterval: isLive ? (false as const) : 10_000,
  retry: 1,
});

export const useZones = (isLive: boolean) =>
  useQuery({ queryKey: ['zones'], queryFn: () => apiGet<Zone[]>('/zones'), ...refresh(isLive) });

const combineSpots = (results: UseQueryResult<ZoneSpots>[]) => ({
  zoneSpots: results.flatMap((r) => (r.data ? [r.data] : [])),
  error: results.find((r) => r.error)?.error ?? null,
  refetch: () => void Promise.all(results.map((r) => r.refetch())),
});

/** The spots of every zone with their current status. */
export const useAllSpots = (zones: Zone[] | undefined, isLive: boolean) =>
  useQueries({
    queries: (zones ?? []).map((zone) => ({
      queryKey: ['spots', zone.id],
      queryFn: () => apiGet<ZoneSpots>(`/zones/${zone.id}/spots`),
      ...refresh(isLive),
    })),
    combine: combineSpots,
  });

/** How full a zone is, in percent. Booked spots count, because nobody else can use them. */
export const zoneLoad = (zone: Pick<Zone, 'total' | 'occupied' | 'booked'>) =>
  zone.total === 0 ? 0 : Math.round(((zone.occupied + zone.booked) / zone.total) * 100);

/** The lots, roads and buildings; the map counts the load of the lots from the spots. */
export const useCampus = () =>
  useQuery({ queryKey: ['campus'], queryFn: () => apiGet<Campus>('/campus'), retry: 1 });

/** Of a zone, a lot or anything else with a Georgian and an English name. */
export const zoneName = (named: { name_ka: string; name_en: string }, language: string) =>
  language === 'ka' ? named.name_ka : named.name_en;
