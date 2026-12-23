import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useSessionStore, type User } from '../stores/session';
import { apiPost } from './client';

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
