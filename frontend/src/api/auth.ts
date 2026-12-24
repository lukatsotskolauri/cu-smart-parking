import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSessionStore, type User } from '../stores/session';
import { apiGet, apiPost } from './client';

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (credentials: { email: string; password: string }) =>
      apiPost<{ access_token: string; user: User }>('/auth/login', credentials),
    onSuccess: ({ access_token, user }) => {
      // Nothing cached for the previous user may stay visible.
      queryClient.removeQueries();
      useSessionStore.getState().signIn(access_token, user);
    },
  });
}

/** The signed-in user. The session keeps them as they were at the login; the trust score changes. */
export function useMe(): User | null {
  const user = useSessionStore((s) => s.user);
  const { data } = useQuery({
    queryKey: ['me', 'user'],
    queryFn: () => apiGet<User>('/auth/me'),
    enabled: user !== null,
    staleTime: 60_000,
    retry: 1,
  });
  return user && (data ?? user);
}
