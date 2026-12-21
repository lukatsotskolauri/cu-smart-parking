import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSessionStore, type Role, type User } from '../stores/session';
import { apiGet, apiPost } from './client';

export const useDevUsers = (role: Role | null, search: string, enabled = true) =>
  useQuery({
    queryKey: ['dev-users', role, search],
    queryFn: () => {
      const params = new URLSearchParams({ q: search });
      if (role) params.set('role', role);
      return apiGet<User[]>(`/auth/dev-users?${params}`);
    },
    enabled,
    placeholderData: keepPreviousData,
    retry: 1,
  });

export function useDevLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: number) =>
      apiPost<{ access_token: string; user: User }>('/auth/dev-login', { user_id: userId }),
    onSuccess: ({ access_token, user }) => {
      // Nothing cached for the previous user may stay visible.
      queryClient.removeQueries();
      useSessionStore.getState().signIn(access_token, user);
    },
  });
}
