import { useQuery } from '@tanstack/react-query';
import type { Role } from '../stores/session';
import { apiGet, apiPost, type Decision, type Explanation } from './client';
import type { SpotType } from './parking';

const HOUR_MS = 3_600_000;

// --- Rules ---

export interface RuleEvaluation {
  trust_score: number;
  decision: Decision;
  trust_rules: { id: string; points: number; text: Explanation }[];
}

/** What the rules say about a booking of the current user; asked again every few seconds. */
export const useRuleEvaluation = (spotType: SpotType, hoursAhead: number, getNow: () => Date) =>
  useQuery({
    queryKey: ['me', 'rules', spotType, hoursAhead],
    queryFn: () => {
      const start = getNow().getTime() + hoursAhead * HOUR_MS;
      return apiPost<RuleEvaluation>('/rules/evaluate', {
        spot_type: spotType,
        start: new Date(start).toISOString(),
        end: new Date(start + HOUR_MS).toISOString(),
      });
    },
    refetchInterval: 5_000,
    retry: 1,
  });

// --- CSP ---

export interface CspRequest {
  id: string;
  role: Role;
  trust_score: number;
  start: string;
  end: string;
  preferred_zone: string | null;
}

export interface CspPlan {
  assignments: {
    request_id: string;
    spot_code: string | null;
    zone: string | null;
    explanation: Explanation;
  }[];
  zones: { zone: string; before: number; after: number }[];
  load_limit: number;
  contested_zones: string[];
  nodes: number;
  backtracks: number;
  is_proven: boolean;
  explanation: Explanation;
}

/** A plan for invented requests. */
export const useCspDemo = (count: number, hoursAhead: number) =>
  useQuery({
    queryKey: ['csp', count, hoursAhead],
    queryFn: async () => {
      const params = new URLSearchParams({
        count: String(count),
        hours_ahead: String(hoursAhead),
      });
      const requests = await apiGet<CspRequest[]>(`/csp/sample-requests?${params}`);
      return { requests, plan: await apiPost<CspPlan>('/csp/assign', { requests }) };
    },
    refetchOnWindowFocus: false,
    retry: 1,
  });

// --- Minimax ---

export interface TreeNode {
  /** Zone code; empty at the root. */
  move: string;
  is_max: boolean;
  value: number;
  pruned: boolean;
  children: TreeNode[];
}

interface SearchStats {
  nodes: number;
  time_ms: number;
}

export interface ZoneAdvice {
  recommended_zone: string;
  risk: number;
  zones: { zone: string; free: number; value: number; risk: number }[];
  rivals_per_turn: number;
  turn_minutes: number;
  minimax: SearchStats;
  alpha_beta: SearchStats;
  tree: TreeNode;
  explanation: Explanation;
}

export interface ZoneQuestion {
  preferred_zone: string | null;
  depth: number;
  /** null = as many as were observed lately. */
  rivals_per_turn: number | null;
}

export const useZoneAdvice = (question: ZoneQuestion) =>
  useQuery({
    queryKey: ['zone-advice', question],
    queryFn: () => apiPost<ZoneAdvice>('/adversarial/recommend-zone', question),
    refetchOnWindowFocus: false,
    retry: 1,
  });
