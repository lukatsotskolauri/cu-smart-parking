import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSessionStore } from '../stores/session';
import { apiGet, apiPost, type ApiCall } from './client';

export interface NotificationAction {
  label_key: string;
  method: ApiCall['method'];
  /** Includes the /api prefix. */
  url: string;
  body: unknown;
}

export interface Notification {
  id: number;
  message_key: string;
  params: Record<string, unknown>;
  created_at: string;
  read: boolean;
  actions: NotificationAction[];
}

const KEY = ['me', 'notifications'];

export function useNotifications() {
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return useQuery({
    queryKey: KEY,
    queryFn: () => apiGet<Notification[]>('/notifications/me'),
    enabled: isLoggedIn,
    refetchInterval: 5_000,
    retry: 1,
  });
}

export function useMarkAsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (upToId: number) => apiPost('/notifications/me/read', { up_to_id: upToId }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export const toCall = ({ method, url, body }: NotificationAction): ApiCall => ({
  method,
  path: url.replace(/^\/api/, ''),
  body: body ?? undefined,
});
