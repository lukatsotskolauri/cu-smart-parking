import { createJSONStorage, type StateStorage } from 'zustand/middleware';

/** localStorage throws when it is blocked or full; the app then works without saving. */
const safeLocalStorage: StateStorage = {
  getItem: (name) => {
    try {
      return window.localStorage.getItem(name);
    } catch {
      return null;
    }
  },
  setItem: (name, value) => {
    try {
      window.localStorage.setItem(name, value);
    } catch {
      // Not saved; nothing else depends on it.
    }
  },
  removeItem: (name) => {
    try {
      window.localStorage.removeItem(name);
    } catch {
      // See setItem.
    }
  },
};

export const safeStorage = <S>() => createJSONStorage<S>(() => safeLocalStorage);
