import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import i18n, { type Language } from '../i18n';

export type Theme = 'light' | 'dark';

interface UiState {
  theme: Theme;
  language: Language;
  toggleTheme: () => void;
  setLanguage: (lng: Language) => void;
}

const systemTheme = (): Theme =>
  window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';

const applyTheme = (theme: Theme) =>
  document.documentElement.classList.toggle('dark', theme === 'dark');

export const useUiStore = create<UiState>()(
  persist(
    (set, get) => ({
      theme: systemTheme(),
      language: 'ka',
      toggleTheme: () => {
        const theme = get().theme === 'dark' ? 'light' : 'dark';
        applyTheme(theme);
        set({ theme });
      },
      setLanguage: (language) => {
        void i18n.changeLanguage(language);
        set({ language });
      },
    }),
    {
      name: 'cu-parking-ui',
      onRehydrateStorage: () => (state) => {
        if (!state) return;
        applyTheme(state.theme);
        void i18n.changeLanguage(state.language);
      },
    },
  ),
);
