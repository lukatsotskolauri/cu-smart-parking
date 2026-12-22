import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { apiGet, apiPost, type Explanation } from './client';
import type { Money } from './payments';

export type SimStatus = 'idle' | 'running' | 'paused' | 'finished';
export type SimPolicy = 'ai' | 'random';
export type ScenarioKey = 'normal' | 'peak' | 'surge' | 'lecture_end' | 'zone_closed';
/** The areas whose decisions the log shows; null for what the scenario itself does. */
export type LogArea = 'search' | 'optimization' | 'knowledge' | 'machine_learning' | null;

export interface Scenario {
  key: ScenarioKey;
  start: string;
  end: string;
  demand: number;
  closed_zones: string[];
  mass_exit_zone: string | null;
}

export interface ZoneLoad {
  code: string;
  total: number;
  free: number;
  booked: number;
  occupied: number;
  load: number;
}

export interface SimMetrics {
  scenario: ScenarioKey;
  policy: SimPolicy;
  now: string;
  progress: number;
  drivers: number;
  requests: number;
  booked: number;
  refused: number;
  no_spot: number;
  check_ins: number;
  on_time: number | null;
  no_shows: number;
  check_outs: number;
  bookings_per_minute: number;
  avg_drive_m: number | null;
  avg_walk_m: number | null;
  revenue: Money;
  balance_score: number | null;
  avg_max_load: number | null;
  prediction_accuracy: number | null;
  zones: ZoneLoad[];
}

export interface LogEntry {
  seq: number;
  at: string;
  area: LogArea;
  kind: string;
  text: Explanation;
}

export interface SimState {
  run: number;
  status: SimStatus;
  speed: number;
  min_speed: number;
  max_speed: number;
  scenario: ScenarioKey | null;
  policy: SimPolicy | null;
  metrics: SimMetrics | null;
  log: LogEntry[];
  dirty: boolean;
  scenarios: Scenario[];
}

export interface Comparison {
  scenario: ScenarioKey;
  status: 'running' | 'done' | 'failed';
  progress: number;
  results: Partial<Record<SimPolicy, SimMetrics>>;
  error: string | null;
}

/** Most recent first, at most this many in the panel. */
const LOG_SIZE = 200;

/** The state of the run, once a second while it runs; the log grows by what is new. */
export function useSimulation() {
  const cursor = useRef({ run: -1, seq: 0 });
  const [log, setLog] = useState<LogEntry[]>([]);
  const query = useQuery({
    queryKey: ['sim'],
    queryFn: () => apiGet<SimState>(`/sim?since=${cursor.current.seq}`),
    refetchInterval: (q) => (q.state.data?.status === 'running' ? 1000 : 5000),
  });
  const { data, refetch } = query;
  useEffect(() => {
    if (!data) return;
    if (data.run !== cursor.current.run) {
      // Another run: its log starts at 1 again, so ask for all of it.
      const first = cursor.current.run === -1 && cursor.current.seq === 0;
      cursor.current = { run: data.run, seq: 0 };
      setLog([]);
      if (!first) {
        void refetch();
        return;
      }
    }
    const fresh = data.log.filter((e) => e.seq > cursor.current.seq);
    if (fresh.length === 0) return;
    cursor.current.seq = fresh[fresh.length - 1].seq;
    setLog((old) => [...fresh.reverse(), ...old].slice(0, LOG_SIZE));
  }, [data, refetch]);
  return { ...query, log };
}

export function useSimControl() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (
      action:
        | { kind: 'start'; scenario: ScenarioKey; speed: number; policy: SimPolicy }
        | { kind: 'pause' | 'reset' },
    ) =>
      action.kind === 'start'
        ? apiPost<SimState>('/sim/start', {
            scenario: action.scenario,
            speed: action.speed,
            policy: action.policy,
          })
        : apiPost<SimState>(`/sim/${action.kind}`, {}),
    // The clock, the map and every list change with the run.
    onSettled: () => queryClient.invalidateQueries(),
  });
}

export const useComparison = () =>
  useQuery({
    queryKey: ['sim', 'compare'],
    queryFn: () => apiGet<Comparison | null>('/sim/compare'),
    refetchInterval: (q) => (q.state.data?.status === 'running' ? 1500 : false),
  });

export function useStartComparison() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (scenario: ScenarioKey) => apiPost<Comparison>('/sim/compare', { scenario }),
    onSuccess: (comparison) => queryClient.setQueryData(['sim', 'compare'], comparison),
  });
}
