import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { perTabStorage } from '../lib/storage';

export type Role = 'student' | 'staff' | 'disabled' | 'admin';

export interface User {
  id: number;
  full_name: string;
  email: string;
  role: Role;
  plate_number: string;
  trust_score: number;
  /** Missing in sessions saved before step 6.5. */
  is_vip_member?: boolean;
}

interface SessionState {
  token: string | null;
  user: User | null;
  signIn: (token: string, user: User) => void;
  signOut: () => void;
}

export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      signIn: (token, user) => set({ token, user }),
      signOut: () => set({ token: null, user: null }),
    }),
    { name: 'cu-parking-session', storage: perTabStorage() },
  ),
);
