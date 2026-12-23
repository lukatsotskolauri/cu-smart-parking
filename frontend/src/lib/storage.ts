import { createJSONStorage, type StateStorage } from 'zustand/middleware';

/** Browser storage throws when it is blocked or full; the app then works without saving. */
const safe = (area: 'localStorage' | 'sessionStorage'): StateStorage<void> => ({
  getItem: (name) => {
    try {
      return window[area].getItem(name);
    } catch {
      return null;
    }
  },
  setItem: (name, value) => {
    try {
      window[area].setItem(name, value);
    } catch {
      // Not saved; nothing else depends on it.
    }
  },
  removeItem: (name) => {
    try {
      window[area].removeItem(name);
    } catch {
      // See setItem.
    }
  },
});
const local = safe('localStorage');
const tab = safe('sessionStorage');

/**
 * Every tab keeps its own value, so two windows can be logged in as different users. New tabs
 * start with the value that was saved last.
 */
const perTab: StateStorage<void> = {
  getItem: (name) => {
    const own = tab.getItem(name) as string | null;
    if (own !== null) return own;
    const last = local.getItem(name) as string | null;
    if (last !== null) tab.setItem(name, last);
    return last;
  },
  setItem: (name, value) => {
    tab.setItem(name, value);
    local.setItem(name, value);
  },
  removeItem: (name) => {
    tab.removeItem(name);
    local.removeItem(name);
  },
};

export const safeStorage = <S>() => createJSONStorage<S>(() => local);
export const perTabStorage = <S>() => createJSONStorage<S>(() => perTab);
