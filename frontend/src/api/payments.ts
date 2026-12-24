import { keepPreviousData, useQueries, useQuery } from '@tanstack/react-query';
import type { TFunction } from 'i18next';
import { apiGet } from './client';
import type { SpotType } from './parking';

/** Amounts are strings with two decimals, e.g. "4.50" (GEL). */
export type Money = string;

export interface CostLine {
  band: string;
  price_per_hour: Money;
  units: number;
  minutes: number;
  /** Began after the booked end. */
  overtime: boolean;
  amount: Money;
}

export interface Cost {
  lines: CostLine[];
  unit_minutes: number;
  free_minutes: number;
  overtime_minutes: number;
  overtime_fee: Money;
  no_show_fee: Money;
  total: Money;
}

/** Always simulated: no card is charged. */
export interface Payment {
  id: number;
  amount: Money;
  status: 'simulated_paid' | 'simulated_refunded';
  is_prepayment: boolean;
  created_at: string;
}

export interface Quote {
  spot_type: SpotType;
  cost: Cost;
}

const quoteParams = (spotId: number, start: string, end: string) =>
  new URLSearchParams({ spot_id: String(spotId), start, end });

/** The estimated cost of a booking before it is confirmed. */
export const useQuote = (request: { spot_id: number; start: string; end: string } | null) =>
  useQuery({
    queryKey: ['quote', request],
    queryFn: () => {
      const { spot_id, start, end } = request!;
      return apiGet<Quote>(`/bookings/quote?${quoteParams(spot_id, start, end)}`);
    },
    enabled: request !== null,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    retry: 1,
  });

const HOUR_MS = 3_600_000;

/** The price per hour of each spot type at `start`, from the quote of an hour on one such spot. */
export function useHourPrices(
  spots: { id: number; type: SpotType }[],
  start: string | undefined,
): ReadonlyMap<SpotType, Money> {
  const examples = [...new Map(spots.map((s) => [s.type, s.id]))];
  const end = start && new Date(Date.parse(start) + HOUR_MS).toISOString();
  const results = useQueries({
    queries: examples.map(([type, id]) => ({
      queryKey: ['quote', 'hour', type, start],
      queryFn: () => apiGet<Quote>(`/bookings/quote?${quoteParams(id, start!, end!)}`),
      enabled: start !== undefined,
      staleTime: 60_000,
      retry: 1,
    })),
  });
  const prices = new Map<SpotType, Money>();
  results.forEach(({ data }, i) => {
    const price = data?.cost.lines[0]?.price_per_hour;
    if (price !== undefined) prices.set(examples[i][0], price);
  });
  return prices;
}

/** "4.50 ₾"; Georgian writes a decimal comma. */
export function formatMoney(t: TFunction, amount: Money | number, language: string): string {
  const value = Number(amount).toFixed(2);
  return t('money.amount', { value: language === 'ka' ? value.replace('.', ',') : value });
}

export const isZero = (amount: Money) => Number(amount) === 0;
