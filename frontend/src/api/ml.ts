import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { apiGet, type Explanation } from './client';

// --- Forecast: regression (Machine Learning) or the LSTM (Neural Networks) ---

export const FORECAST_MODELS = ['linear', 'boosting', 'lstm'] as const;
export type ForecastModel = (typeof FORECAST_MODELS)[number];
export type ForecastTarget = 'occupancy' | 'revenue';

export interface ForecastPoint {
  at: string;
  /** Occupancy as a share (0 to 1), revenue in GEL as a string; null where not known. */
  actual: number | string | null;
  predicted: number | string | null;
}

export interface ZoneForecast {
  code: string;
  name_ka: string;
  name_en: string;
  capacity: number;
  points: ForecastPoint[];
}

export interface Forecast {
  model: ForecastModel;
  area: 'machine_learning' | 'neural_networks';
  target: ForecastTarget;
  origin: string;
  trained_until: string;
  test_mae: number;
  zones: ZoneForecast[];
  explanation: Explanation;
}

/** The LSTM looks this many hours ahead; the regression could look further. */
export const FORECAST_HOURS = 6;

export const useForecast = (model: ForecastModel, target: ForecastTarget) =>
  useQuery({
    queryKey: ['forecast', model, target],
    queryFn: () =>
      apiGet<Forecast>(
        `/forecast/zones?${new URLSearchParams({ model, target, hours: String(FORECAST_HOURS) })}`,
      ),
    placeholderData: keepPreviousData,
    // The virtual clock moves on, and with it the hour of "now".
    refetchInterval: 60_000,
    retry: 1,
  });

// --- Metrics ---

export interface Mae {
  mae: number;
  mae_day_hours: number;
}

export interface Metrics {
  trained_at: string;
  trained_until: string;
  test_from: string;
  test_until: string;
  regression: Record<ForecastTarget, Record<'linear' | 'boosting' | 'average', Mae>>;
  comparison: Record<
    'linear' | 'boosting' | 'lstm' | 'persistence',
    Mae & { mae_by_hours_ahead: number[] }
  >;
  windows: number;
  lstm_weights: number;
  lstm_epochs: number;
  seconds: Record<string, number>;
  explanation: Explanation;
}

export const useMlMetrics = () =>
  useQuery({
    queryKey: ['ml', 'metrics'],
    queryFn: () => apiGet<Metrics>('/ml/metrics'),
    retry: 1,
  });

// --- Driver clusters ---

export interface Cluster {
  index: number;
  key: string;
  name: Explanation;
  description: Explanation;
  size: number;
  center: Record<string, number>;
}

export interface DriverPoint {
  arrival_hour: number;
  days_per_week: number;
  cluster: number;
  is_me: boolean;
}

export interface Clusters {
  k: number;
  drivers: number;
  choices: { k: number; inertia: number; silhouette: number }[];
  clusters: Cluster[];
  points: DriverPoint[];
  mine: {
    status: 'ok' | 'anonymous' | 'not_enough_data';
    cluster: number | null;
    explanation: Explanation | null;
  };
}

/** Under 'me': it changes with the login. */
export const useClusters = () =>
  useQuery({
    queryKey: ['me', 'clusters'],
    queryFn: () => apiGet<Clusters>('/ml/clusters'),
    retry: 1,
  });
