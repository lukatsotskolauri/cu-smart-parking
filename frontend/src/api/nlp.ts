import { useMutation } from '@tanstack/react-query';
import { apiPost, type Explanation } from './client';
import type { SpotType } from './parking';

export type MissingField = 'date' | 'start_time' | 'duration';

export interface ParsedBooking {
  text: string;
  language: 'ka' | 'en';
  intent: 'book' | 'price';
  /** llm: the optional language model filled what the rules missed. */
  source: 'rules' | 'llm';
  confidence: number;
  fields: {
    date: string | null;
    start_time: string | null;
    duration_minutes: number | null;
    zone_preference: string | null;
    lot: 'west' | 'central' | 'north_east' | null;
    spot_type: SpotType | null;
  };
  /** Ask for these, in this order. */
  missing: MissingField[];
  assumed: string[];
  found: { field: string; text: string }[];
  unknown_words: string[];
  zones: string[];
  unknown_zone: string | null;
  start: string | null;
  end: string | null;
  /** GEL as a string. */
  price: string | null;
  suggestion: {
    spot_id: number;
    spot_code: string;
    zone_code: string;
    spot_type: SpotType;
    walk_m: number;
    /** A VIP spot for a non-member: the estimate is paid in advance (simulated). */
    prepay: boolean;
  } | null;
  /** An error key: why this cannot be booked as it is. */
  problem: string | null;
  problem_params: Record<string, unknown>;
  explanation: Explanation;
}

/** A mutation, not a query: every message is a new question. */
export const useParseBooking = () =>
  useMutation({
    mutationFn: (text: string) => apiPost<ParsedBooking>('/nlp/parse-booking', { text }),
  });
