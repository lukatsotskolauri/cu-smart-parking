import { keepPreviousData, useQuery } from '@tanstack/react-query';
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

// --- Naive Bayes ---

export const LECTURE_PHASES = ['just_ended', '0-15', '15-30', '30-60', '60+', 'none'] as const;

export interface Conditions {
  zone: string;
  /** 0 = Monday */
  weekday: number;
  hour: number;
  lecture: (typeof LECTURE_PHASES)[number];
  leaving_soon: boolean;
}

export interface FreeSoon {
  horizon: number;
  conditions: Conditions;
  probability: number;
  prior: number;
  evidence: {
    feature: keyof Conditions;
    yes_count: number;
    yes_total: number;
    p_if_yes: number;
    no_count: number;
    no_total: number;
    p_if_no: number;
  }[];
  zone_now: { cars: number; leaving_soon: number; expected_free: number; any_free: number } | null;
  explanation: Explanation;
}

/** What is not chosen is taken from this moment. */
export const useFreeSoon = (horizon: number, zone: string, chosen: Partial<Conditions>) =>
  useQuery({
    queryKey: ['free-soon', horizon, zone, chosen],
    queryFn: () => apiGet<FreeSoon>(`/predict/free-soon?${query({ ...chosen, zone, horizon })}`),
    placeholderData: keepPreviousData,
    retry: 1,
  });

// --- HMM ---

export type SpotState = 'free' | 'occupied' | 'leaving_soon';

export interface HmmStep {
  at: string;
  observation: string;
  /** In the order of `states`. */
  belief: number[];
  viterbi: SpotState;
  actual: SpotState;
}

export interface HmmDay {
  spot_code: string;
  day: string;
  states: SpotState[];
  symbols: string[];
  transition: number[][];
  emission: number[][];
  steps: HmmStep[];
  accuracy: number | null;
  explanation: Explanation;
}

/** `day` is a date like "2026-12-17". */
export const useHmmDay = (spotId: number | undefined, day: string | undefined) =>
  useQuery({
    queryKey: ['hmm', spotId, day],
    queryFn: () => apiGet<HmmDay>(`/predict/hmm?${query({ spot_id: spotId, day })}`),
    enabled: spotId !== undefined && day !== undefined,
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
    retry: 1,
  });
