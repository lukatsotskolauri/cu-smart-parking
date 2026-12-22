import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { apiGet, apiPost } from './client';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  version: string;
  database: 'ok' | 'unavailable';
  data_source: string;
  data_source_available: boolean;
  timezone: string;
  virtual_time: string;
  clock_speed: number;
  dev_mode: boolean;
  /** Every signed-in user may run the simulator. */
  demo_mode: boolean;
}

export const useHealth = () =>
  useQuery({
    queryKey: ['health'],
    queryFn: () => apiGet<HealthResponse>('/health'),
    refetchInterval: 10_000,
    retry: 1,
  });

/** Whether the cars, bookings and history come from the generator instead of real sensors. */
export const useIsMockData = () => useHealth().data?.data_source === 'mock';

/** The server's virtual time, running on between two requests at the server's speed. */
export function useVirtualClock() {
  const { data, dataUpdatedAt } = useHealth();
  const [realNow, setRealNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setRealNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const at = (real: number) =>
    data &&
    new Date(Date.parse(data.virtual_time) + Math.max(0, real - dataUpdatedAt) * data.clock_speed);
  return {
    now: at(realNow),
    /** Exact time for event handlers; `now` is only updated every second. */
    getNow: () => at(Date.now()) ?? new Date(),
    speed: data?.clock_speed ?? 1,
    devMode: data?.dev_mode ?? false,
  };
}

export interface ClockUpdate {
  reset?: boolean;
  set?: string;
  advance_minutes?: number;
  speed?: number;
}

export function useSetClock() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (update: ClockUpdate) => apiPost('/dev/clock', update),
    onSuccess: () => queryClient.invalidateQueries(), // everything depends on the time
  });
}
