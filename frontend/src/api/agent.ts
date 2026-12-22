import { useQuery } from '@tanstack/react-query';
import { useSessionStore } from '../stores/session';
import type { AiArea } from '../components/badges';
import { apiGet, type ApiCall, type Explanation } from './client';
import type { Money } from './payments';

export interface Contribution {
  area: AiArea;
  /** astar, minimax_alpha_beta, regression, forward_chaining, naive_bayes_hmm */
  method: string;
  finding: Explanation;
}

export interface AgentAction {
  /** GET opens a page of the app; the others change a booking. */
  method: 'POST' | 'DELETE' | 'GET';
  /** With the /api prefix for POST and DELETE. */
  url: string;
  body: unknown;
}

export interface Recommendation {
  kind: 'release' | 'check_in' | 'book' | 'park_now';
  /** 0 to 1, how much it serves the performance measure. */
  utility: number;
  title: Explanation;
  explanation: Explanation;
  contributions: Contribution[];
  price: Money;
  start: string | null;
  end: string | null;
  spot_id: number | null;
  spot_code: string | null;
  zone_code: string | null;
  booking_id: number | null;
  action: AgentAction | null;
}

export interface Advice {
  percepts: {
    now: string;
    campus_load: number;
    lecture_days_without_booking: number;
    live_bookings: number;
    trust_score: number;
    cancelled_lectures: number;
    forecast: boolean;
  };
  recommendations: Recommendation[];
}

/** Under the 'me' key, so it is asked again after every change to a booking. */
export function useRecommendations() {
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return useQuery({
    queryKey: ['me', 'agent'],
    queryFn: () => apiGet<Advice>('/agent/recommendations'),
    enabled: isLoggedIn,
    refetchInterval: 60_000,
    retry: 1,
  });
}

export const toBookingCall = ({ method, url, body }: AgentAction): ApiCall | null =>
  method === 'GET' ? null : { method, path: url.replace(/^\/api/, ''), body: body ?? undefined };
