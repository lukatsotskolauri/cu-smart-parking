import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiDelete, apiGet, apiPut, apiCall, type Explanation } from './client';
import { useBookingChange } from './bookings';
import type { SpotStatus, SpotType } from './parking';
import type { Money } from './payments';

export interface StatusCounts {
  code: string;
  name_ka: string;
  name_en: string;
  total: number;
  free: number;
  booked: number;
  /** Includes leaving soon. */
  occupied: number;
  leaving_soon: number;
  closed: number;
}

export interface Dashboard {
  now: string;
  lots: StatusCounts[];
  zones: StatusCounts[];
  revenue: {
    paid: Money;
    refunded: Money;
    net: Money;
    payments: number;
    by_type: Partial<Record<SpotType, Money>>;
  };
  vip: {
    spots: number;
    in_use: number;
    bookings_today: number;
    by_members: number;
    prepaid: number;
    revenue_today: Money;
  };
  live_bookings: number;
}

export interface PunctualityStats {
  day: string;
  tolerance_minutes: number;
  arrivals: number;
  early: number;
  on_time: number;
  late_arrivals: number;
  on_time_percent: number | null;
  average_lateness_minutes: number | null;
  no_shows: number;
  departures: number;
  overstayed: number;
  by_lot: {
    lot: string;
    arrivals: number;
    on_time_percent: number | null;
    late_arrivals: number;
    no_shows: number;
  }[];
}

export type AdminBookingStatus = 'booked' | 'checked_in' | 'checked_out' | 'cancelled' | 'no_show';

export interface AdminBooking {
  id: number;
  user_id: number;
  user_name: string;
  plate: string;
  spot_id: number;
  spot_code: string;
  spot_type: SpotType;
  zone_code: string;
  start: string;
  end: string;
  status: AdminBookingStatus;
  check_in_deadline: string | null;
  checked_in_at: string | null;
}

export interface AdminSpot {
  id: number;
  code: string;
  type: SpotType;
  is_active: boolean;
  /** Null for a closed spot. */
  status: SpotStatus | null;
}

export interface AdminZone {
  id: number;
  code: string;
  lot_code: string;
  name_ka: string;
  name_en: string;
  spots: AdminSpot[];
}

export interface AdminUser {
  id: number;
  full_name: string;
  email: string;
  role: 'student' | 'staff' | 'disabled' | 'admin';
  plate: string;
  trust_score: number;
  is_vip_member: boolean;
  cluster: number | null;
  cluster_name: Explanation | null;
  no_shows: number;
}

export type SettingKind = 'minutes' | 'hours' | 'count' | 'money' | 'share';

export interface RuleSetting {
  name: string;
  kind: SettingKind;
  /** Money as a string such as "3.00". */
  value: number | string;
  default: number | string;
  low: number;
  high: number;
}

export interface KnowledgeRule {
  id: string;
  topic: string;
  formula: string;
  text: Explanation;
  enabled: boolean;
  points: number | null;
  default_points: number | null;
}

export interface KnowledgeParameter {
  name: string;
  value: number;
  default: number;
  unit: string | null;
  low: number;
  high: number;
}

export interface Knowledge {
  rules: KnowledgeRule[];
  parameters: KnowledgeParameter[];
}

export interface KnowledgeChange {
  parameters: Record<string, number>;
  points: Record<string, number>;
  disabled: string[];
}

export interface AuditLine {
  at: string;
  kind: string;
  booking_id: number | null;
  user: string | null;
  spot: string | null;
  actor: string | null;
  details: Record<string, unknown>;
}

export interface TariffBand {
  spot_type: SpotType;
  /** 0 = Monday … 6 = Sunday. */
  weekdays: number[];
  band: string;
  start_time: string;
  end_time: string;
  price_per_hour: Money;
  free_minutes: number;
}

export interface Tariffs {
  bands: TariffBand[];
  unit_minutes: number;
  overtime_surcharge_per_hour: Money;
  no_show_fee: Money;
  fallback_type: SpotType;
}

const LIVE = 5_000;

export const useDashboard = () =>
  useQuery({
    queryKey: ['admin', 'dashboard'],
    queryFn: () => apiGet<Dashboard>('/admin/dashboard'),
    refetchInterval: LIVE,
  });

export const usePunctualityStats = () =>
  useQuery({
    queryKey: ['admin', 'punctuality'],
    queryFn: () => apiGet<PunctualityStats>('/stats/punctuality'),
    refetchInterval: 30_000,
  });

export const useAdminBookings = (scope: 'live' | 'today', q: string) =>
  useQuery({
    queryKey: ['admin', 'bookings', scope, q],
    queryFn: () =>
      apiGet<AdminBooking[]>(
        `/admin/bookings?${new URLSearchParams({ scope, ...(q ? { q } : {}) }).toString()}`,
      ),
    refetchInterval: LIVE,
  });

export type AdminOperation = 'check-in' | 'check-out' | 'cancel';

/** On behalf of the driver; like every booking change it disables the other buttons meanwhile. */
export function useAdminOperation() {
  const queryClient = useQueryClient();
  return useBookingChange(async ({ id, operation }: { id: number; operation: AdminOperation }) => {
    const booking = await apiCall<AdminBooking>({
      method: 'POST',
      path: `/admin/bookings/${id}/${operation}`,
    });
    await queryClient.invalidateQueries({ queryKey: ['admin'] });
    return booking;
  });
}

export const useAdminSpots = () =>
  useQuery({
    queryKey: ['admin', 'spots'],
    queryFn: () => apiGet<AdminZone[]>('/admin/spots'),
    refetchInterval: LIVE,
  });

function useAdminChange<Variables, Result>(mutationFn: (variables: Variables) => Promise<Result>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    // Spots and rules change what every page shows.
    onSettled: () => queryClient.invalidateQueries(),
  });
}

export const useChangeSpot = () =>
  useAdminChange(({ id, ...body }: { id: number; is_active?: boolean; type?: SpotType }) =>
    apiCall<AdminSpot>({ method: 'PATCH', path: `/admin/spots/${id}`, body }),
  );

export const useChangeZone = () =>
  useAdminChange(({ id, is_active }: { id: number; is_active: boolean }) =>
    apiCall<AdminZone>({ method: 'PATCH', path: `/admin/zones/${id}`, body: { is_active } }),
  );

export const useAdminUsers = (q: string) =>
  useQuery({
    queryKey: ['admin', 'users', q],
    queryFn: () => apiGet<AdminUser[]>(`/admin/users${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  });

export const useChangeTrust = () =>
  useAdminChange(({ id, ...body }: { id: number; score: number; reason: string }) =>
    apiCall<AdminUser>({ method: 'POST', path: `/admin/users/${id}/trust`, body }),
  );

export const useRuleSettings = () =>
  useQuery({
    queryKey: ['admin', 'settings'],
    queryFn: () => apiGet<RuleSetting[]>('/admin/settings'),
  });

export const useChangeSettings = () =>
  useAdminChange((values: Record<string, number | string>) =>
    apiPut<RuleSetting[]>('/admin/settings', { values }),
  );

export const useResetSettings = () => useAdminChange(() => apiDelete('/admin/settings'));

export const useKnowledge = () =>
  useQuery({
    queryKey: ['admin', 'knowledge'],
    queryFn: () => apiGet<Knowledge>('/admin/knowledge'),
  });

export const useChangeKnowledge = () =>
  useAdminChange((change: KnowledgeChange) => apiPut<Knowledge>('/admin/knowledge', change));

export const useAudit = (filter: { booking_id?: number; user_id?: number }) =>
  useQuery({
    queryKey: ['admin', 'audit', filter],
    queryFn: () => {
      const params = new URLSearchParams({ limit: '200' });
      if (filter.booking_id) params.set('booking_id', String(filter.booking_id));
      if (filter.user_id) params.set('user_id', String(filter.user_id));
      return apiGet<AuditLine[]>(`/admin/audit?${params.toString()}`);
    },
    refetchInterval: LIVE,
  });

export const useTariffs = () =>
  useQuery({ queryKey: ['tariffs'], queryFn: () => apiGet<Tariffs>('/tariffs') });

export const useReplaceTariff = () =>
  useAdminChange(
    ({ spotType, bands }: { spotType: SpotType; bands: Omit<TariffBand, 'spot_type'>[] }) =>
      apiPut<Tariffs>(`/tariffs/${spotType}`, bands),
  );
