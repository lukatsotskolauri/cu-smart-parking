import { useQuery } from '@tanstack/react-query';
import { apiGet } from './client';

export interface HealthResponse {
  status: 'ok' | 'degraded';
  version: string;
  database: 'ok' | 'unavailable';
  data_source: string;
  data_source_available: boolean;
  timezone: string;
  virtual_time: string;
  clock_speed: number;
}

export const useHealth = () =>
  useQuery({
    queryKey: ['health'],
    queryFn: () => apiGet<HealthResponse>('/health'),
    refetchInterval: 10_000,
    retry: 1,
  });
