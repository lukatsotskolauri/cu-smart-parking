import {
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import { apiGet, apiPost } from './client';

export type SpotType = 'regular' | 'disabled' | 'staff' | 'ev';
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
}

export interface ZoneSpots {
  zone_id: number;
  at: string;
  spots: Spot[];
}

export interface Booking {
  id: number;
  spot_code: string;
  start: string;
  end: string;
}

const REFRESH = { refetchInterval: 10_000, retry: 1 };

export const useZones = () =>
  useQuery({ queryKey: ['zones'], queryFn: () => apiGet<Zone[]>('/zones'), ...REFRESH });

const combineSpots = (results: UseQueryResult<ZoneSpots>[]) => ({
  zoneSpots: results.flatMap((r) => (r.data ? [r.data] : [])),
  error: results.find((r) => r.error)?.error ?? null,
});

/** The spots of every zone with their current status. */
export const useAllSpots = (zones: Zone[] | undefined) =>
  useQueries({
    queries: (zones ?? []).map((zone) => ({
      queryKey: ['spots', zone.id],
      queryFn: () => apiGet<ZoneSpots>(`/zones/${zone.id}/spots`),
      ...REFRESH,
    })),
    combine: combineSpots,
  });

export function useBookSpot() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { spot_id: number; start: string; end: string }) =>
      apiPost<Booking>('/bookings', body),
    // Also after an error: "spot taken" means the map is out of date.
    onSettled: () =>
      Promise.all(
        ['zones', 'spots', 'me'].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
      ),
  });
}

/** How full a zone is, in percent. Booked spots count, because nobody else can use them. */
export const zoneLoad = (zone: Zone) =>
  zone.total === 0 ? 0 : Math.round(((zone.occupied + zone.booked) / zone.total) * 100);

export const zoneName = (zone: Zone, language: string) =>
  language === 'ka' ? zone.name_ka : zone.name_en;
