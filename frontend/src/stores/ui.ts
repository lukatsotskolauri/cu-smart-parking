import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import i18n, { type Language } from '../i18n';
import { safeStorage } from '../lib/storage';

export type Theme = 'light' | 'dark';

interface UiState {
  /** null = no choice made yet, follow the system. */
  chosenTheme: Theme | null;
  systemTheme: Theme;
  language: Language;
  setTheme: (theme: Theme) => void;
  setLanguage: (language: Language) => void;
}

const darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
const systemTheme = (): Theme => (darkQuery.matches ? 'dark' : 'light');

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      chosenTheme: null,
      systemTheme: systemTheme(),
      language: 'ka' as Language,
      setTheme: (chosenTheme) => set({ chosenTheme }),
      setLanguage: (language) => set({ language }),
    }),
    {
      name: 'cu-parking-ui',
      version: 1, // version 0 saved the theme even if nobody had chosen it
      migrate: (old) => {
        const { language } = old as Partial<UiState>;
        return { chosenTheme: null, language: language ?? 'ka' } as UiState;
      },
      storage: safeStorage(),
      partialize: ({ chosenTheme, language }) => ({ chosenTheme, language }) as UiState,
    },
  ),
);

export const useTheme = () => useUiStore((s) => s.chosenTheme ?? s.systemTheme);

function apply({ chosenTheme, systemTheme, language }: UiState) {
  document.documentElement.classList.toggle('dark', (chosenTheme ?? systemTheme) === 'dark');
  if (i18n.language !== language) void i18n.changeLanguage(language);
}

apply(useUiStore.getState());
useUiStore.subscribe(apply);
darkQuery.addEventListener('change', () => useUiStore.setState({ systemTheme: systemTheme() }));
