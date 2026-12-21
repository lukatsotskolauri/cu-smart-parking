import { useQueries, useQuery, type UseQueryResult } from '@tanstack/react-query';
import { apiGet } from './client';

export type SpotType = 'regular' | 'vip' | 'disabled' | 'staff' | 'ev';
export type SpotStatus = 'free' | 'booked' | 'occupied' | 'leaving_soon';

/** Coordinates are meters; y grows downwards. */
export interface Zone {
  id: number;
  code: string;
  name_ka: string;
  name_en: string;
  x: number;
  y: number;
  entrance_distance_m: number;
  total: number;
  free: number;
  booked: number;
  occupied: number;
  leaving_soon: number;
}

export interface Spot {
  id: number;
  code: string;
  type: SpotType;
  x: number;
  y: number;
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
export const zoneLoad = (zone: Zone) =>
  zone.total === 0 ? 0 : Math.round(((zone.occupied + zone.booked) / zone.total) * 100);

export const zoneName = (zone: Zone, language: string) =>
  language === 'ka' ? zone.name_ka : zone.name_en;
