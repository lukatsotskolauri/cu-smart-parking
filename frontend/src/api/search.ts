import { useQuery } from '@tanstack/react-query';
import { ApiError, apiGet, apiPost } from './client';

export const ALGORITHMS = ['bfs', 'dfs', 'greedy', 'astar'] as const;
export type Algorithm = (typeof ALGORITHMS)[number];

export interface GraphNode {
  id: number;
  code: string;
  type: 'entrance' | 'intersection' | 'spot';
  x: number;
  y: number;
}

export interface RoadGraph {
  nodes: GraphNode[];
  /** Pairs of node ids. */
  edges: [number, number][];
}

export interface SpotRoute {
  algorithm: Algorithm;
  spot_id: number;
  spot_code: string;
  path: { node_id: number; x: number; y: number }[];
  cost: number;
  distance_m: number;
  nodes_expanded: number;
  expansion_order: number[];
  time_ms: number;
  explanation: { ka: string; en: string };
}

export interface Comparison {
  /** Node ids of all spots that match. */
  goals: number[];
  results: SpotRoute[];
}

export interface Wish {
  entrance: string;
  /** Zone code; null = any. */
  zone: string | null;
}

const toBody = ({ entrance, zone }: Wish) => ({ entrance, preferences: { zone } });

export const useRoadGraph = () =>
  useQuery({
    queryKey: ['road-graph'],
    queryFn: () => apiGet<RoadGraph>('/search/graph'),
    staleTime: Infinity,
    retry: 1,
  });

/** A result must not change by itself while somebody looks at it. */
const ON_REQUEST = {
  staleTime: Infinity,
  gcTime: 0,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
  // "No free spot matches" does not change by asking again.
  retry: (failures: number, error: Error) =>
    failures < 1 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
};

export const useBestSpot = (wish: Wish | null) =>
  useQuery({
    queryKey: ['best-spot', wish],
    queryFn: () => apiPost<SpotRoute>('/search/best-spot', toBody(wish!)),
    enabled: wish !== null,
    ...ON_REQUEST,
  });

export const useComparison = (wish: Wish) =>
  useQuery({
    queryKey: ['search-comparison', wish],
    queryFn: () => apiPost<Comparison>('/search/compare', toBody(wish)),
    ...ON_REQUEST,
  });
