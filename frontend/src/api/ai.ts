import { keepPreviousData, useQuery } from '@tanstack/react-query';
import type { Role } from '../stores/session';
import {
  apiGet,
  apiPost,
  type Decision,
  type Explanation,
  type Proof,
  type ProofStep,
  type Statement,
} from './client';
import type { SpotType } from './parking';

const HOUR_MS = 3_600_000;

// --- Knowledge base ---

export interface CanBookQuestion {
  user_id: number;
  spot_id: number;
  /** What if the spot had another type or the driver was a member; null = as it really is. */
  spot_type: SpotType | null;
  is_vip_member: boolean | null;
}

export interface CanBookAnswer {
  decision: Decision;
  facts: Statement[];
  /** All rules that fired, in that order. */
  fired: ProofStep[];
  model_check: {
    answer: boolean | null;
    agrees: boolean;
    propositions: number;
    visited: number;
    models: number;
  };
  spot_is_free: boolean;
}

/** Can this user book this spot for an hour? Asked again every few seconds. */
export const useCanBook = (question: CanBookQuestion, hoursAhead: number, getNow: () => Date) =>
  useQuery({
    queryKey: ['me', 'can-book', question, hoursAhead],
    queryFn: () => {
      const start = getNow().getTime() + hoursAhead * HOUR_MS;
      return apiPost<CanBookAnswer>('/knowledge/can-book', {
        ...question,
        start: new Date(start).toISOString(),
        end: new Date(start + HOUR_MS).toISOString(),
      });
    },
    placeholderData: keepPreviousData,
    refetchInterval: 5_000,
    retry: 1,
  });

export interface TrustQuestion {
  event: 'no_show' | 'cancel' | 'enter';
  minutes: number;
}

/** What a behaviour would do to the trust score of the current user. */
export const useTrustProof = ({ event, minutes }: TrustQuestion) =>
  useQuery({
    queryKey: ['me', 'trust-proof', event, minutes],
    queryFn: () =>
      apiGet<{ before: number; after: number; proofs: Proof[] }>(
        `/knowledge/trust?event=${event}&minutes=${minutes}`,
      ),
    retry: 1,
  });

export interface KnownRulesData {
  rules: { id: string; formula: string; text: Explanation; points: number | null }[];
  parameters: Record<string, string>;
}

export const useKnownRules = () =>
  useQuery({
    queryKey: ['known-rules'],
    queryFn: () => apiGet<KnownRulesData>('/knowledge/rules'),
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
