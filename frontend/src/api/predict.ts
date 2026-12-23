import { useQuery } from '@tanstack/react-query';
import { apiGet, type Explanation } from './client';
import type { SpotStatus } from './parking';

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
