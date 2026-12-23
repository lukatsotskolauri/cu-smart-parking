import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiGet, type Explanation } from './client';
import type { Spot, SpotStatus } from './parking';

const query = (params: Record<string, string | number | boolean | undefined>) =>
  new URLSearchParams(
    Object.entries(params).flatMap(([key, value]) =>
      value === undefined ? [] : [[key, String(value)]],
    ),
  );

// --- The chance of a spot ---

export interface SpotChance {
  at: string;
  probability: number;
  explanation: Explanation;
}

/** `status` is only part of the key: a new status is worth a new question. */
export const useSpotChance = (spotId: number, status: SpotStatus, at: string | undefined) =>
  useQuery({
    queryKey: ['me', 'chance', spotId, at, status],
    queryFn: () => apiGet<SpotChance>(`/predict/chance?${query({ spot_id: spotId, at })}`),
    enabled: at !== undefined,
    refetchInterval: 15_000,
    placeholderData: (previous, last) => (last?.queryKey[2] === spotId ? previous : undefined),
    retry: 1,
  });

/** Zero means that this driver may not use the spot at all. No other forecast is ever certain. */
export const chancePercent = (probability: number) =>
  probability === 0 ? 0 : Math.min(99, Math.max(1, Math.round(probability * 100)));

/** Every chance takes the server a while, so a list leaves room for other requests. */
const AT_ONCE = 3;

/**
 * The chances of many spots by spot id, asked a few at a time in the given order. Not under 'me':
 * a booking must not wait until the whole list is asked again.
 */
export function useSpotChances(spots: Pick<Spot, 'id' | 'status'>[], at: string | undefined) {
  const queryClient = useQueryClient();
  const keyOf = ({ id, status }: Pick<Spot, 'id' | 'status'>) => ['chances', id, at, status];
  const isDone = (spot: Pick<Spot, 'id' | 'status'>) =>
    (queryClient.getQueryState(keyOf(spot))?.status ?? 'pending') !== 'pending';
  const next = new Set(spots.filter((s) => !isDone(s)).slice(0, AT_ONCE));
  const results = useQueries({
    queries: spots.map((spot) => ({
      queryKey: keyOf(spot),
      queryFn: () => apiGet<SpotChance>(`/predict/chance?${query({ spot_id: spot.id, at })}`),
      enabled: at !== undefined && next.has(spot),
      staleTime: Infinity,
      retry: 1,
    })),
  });
  const chances = new Map<number, number>();
  results.forEach(({ data }, i) => {
    if (data) chances.set(spots[i].id, chancePercent(data.probability));
  });
  return { chances, isPending: next.size > 0 };
}
