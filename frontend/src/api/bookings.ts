import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSessionStore } from '../stores/session';
import { apiCall, apiGet, apiGetText, type ApiCall } from './client';

export type BookingStatus = 'booked' | 'checked_in' | 'checked_out' | 'cancelled' | 'no_show';

export interface Booking {
  id: number;
  spot_id: number;
  spot_code: string;
  start: string;
  end: string;
  status: BookingStatus;
  check_in_deadline: string | null;
  checked_in_at: string | null;
  checked_out_at: string | null;
  leaving_at: string | null;
}

export interface BookingRules {
  max_hours: number;
  start_tolerance_minutes: number;
  check_in_early_minutes: number;
  free_cancel_minutes: number;
}

export interface BookingRequest {
  spot_id: number;
  start: string;
  end: string;
}

export interface Alternative {
  spot_id: number;
  spot_code: string;
  distance_m: number;
  explanation: { ka: string; en: string };
}

export const isActive = ({ status }: Booking) => status === 'booked' || status === 'checked_in';

export function useMyBookings() {
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return useQuery({
    queryKey: ['me', 'bookings'],
    queryFn: () => apiGet<Booking[]>('/bookings/me'),
    enabled: isLoggedIn,
    refetchInterval: 5_000, // background jobs change bookings too
    retry: 1,
  });
}

export const useBookingRules = () =>
  useQuery({
    queryKey: ['booking-rules'],
    queryFn: () => apiGet<BookingRules>('/bookings/rules'),
    staleTime: Infinity,
    retry: 1,
  });

/** The QR code of an active booking as an image URL. */
export const useQrCode = (bookingId: number) =>
  useQuery({
    queryKey: ['qr', bookingId],
    queryFn: async () => {
      const svg = await apiGetText(`/bookings/${bookingId}/qr`);
      return `data:image/svg+xml,${encodeURIComponent(svg)}`;
    },
    staleTime: Infinity,
    retry: 1,
  });

/** The nearest spot that is free for the same time; asks only when there is a request. */
export const useAlternative = (request: BookingRequest | null) =>
  useQuery({
    queryKey: ['me', 'alternative', request],
    queryFn: () => {
      const { spot_id, start, end } = request!;
      return apiGet<Alternative>(
        `/spots/${spot_id}/alternative?${new URLSearchParams({ start, end })}`,
      );
    },
    enabled: request !== null,
    retry: false,
    gcTime: 0,
  });

/** All changes to bookings share this key, so one at a time can be sent (see useBookingBusy). */
const MUTATION_KEY = ['booking'];

function useBookingChange<Variables>(mutationFn: (variables: Variables) => Promise<Booking>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: MUTATION_KEY,
    mutationFn,
    // Also after an error, which usually means that the screen is out of date. The buttons stay
    // disabled until the new state is here.
    onSettled: () =>
      Promise.all(
        ['zones', 'spots', 'me'].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
      ),
  });
}

export const useBookingAction = () => useBookingChange((call: ApiCall) => apiCall<Booking>(call));

/** True while any change to a booking is being sent, from whichever screen. */
export const useBookingBusy = () => useIsMutating({ mutationKey: MUTATION_KEY }) > 0;

export const bookingCalls = {
  create: (body: BookingRequest): ApiCall => ({ method: 'POST', path: '/bookings', body }),
  checkIn: (id: number): ApiCall => ({
    method: 'POST',
    path: `/bookings/${id}/check-in`,
    body: { method: 'button' },
  }),
  checkOut: (id: number): ApiCall => ({ method: 'POST', path: `/bookings/${id}/check-out` }),
  extend: (id: number, minutes: number): ApiCall => ({
    method: 'POST',
    path: `/bookings/${id}/extend`,
    body: { minutes },
  }),
  leavingSoon: (id: number, minutes: number): ApiCall => ({
    method: 'POST',
    path: `/bookings/${id}/leaving-soon`,
    body: { minutes },
  }),
  cancel: (id: number): ApiCall => ({ method: 'DELETE', path: `/bookings/${id}` }),
};

/** Check in with a scanned code. Without a code, "scan" the booking's own one (mock mode). */
export const useScanCheckIn = () =>
  useBookingChange(async ({ bookingId, code }: { bookingId: number; code?: string }) => {
    const path = `/bookings/${bookingId}`;
    const token = code ?? (await apiGet<{ token: string }>(`${path}/qr-token`)).token;
    return apiCall<Booking>({
      method: 'POST',
      path: `${path}/check-in`,
      body: { method: 'qr', qr_token: token },
    });
  });
