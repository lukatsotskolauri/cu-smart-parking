import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Whether a part of the page covers the whole screen. The part covers the page with its own
 * styles while `isFull`; the Fullscreen API, where it exists (not on iPhones), only hides the
 * browser around it. So toasts and dialogs keep working in both cases.
 */
export function useFullscreen() {
  const [isFull, setFull] = useState(false);
  const wanted = useRef(false);

  const exit = useCallback(() => {
    wanted.current = false;
    setFull(false);
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
  }, []);

  const enter = useCallback(() => {
    wanted.current = true;
    setFull(true);
    void document.documentElement
      .requestFullscreen?.()
      // Closed again before the browser was ready.
      .then(() => {
        if (!wanted.current) exit();
      })
      .catch(() => {}); // refused: the page itself is still covered
  }, [exit]);

  useEffect(() => {
    if (!isFull) return;
    // In real fullscreen the browser handles Esc itself and only reports the change.
    const onChange = () => {
      if (!document.fullscreenElement) exit();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) exit();
    };
    const covered = document.querySelectorAll('[data-app-chrome]');
    covered.forEach((element) => element.setAttribute('inert', ''));
    document.addEventListener('fullscreenchange', onChange);
    document.addEventListener('keydown', onKey);
    return () => {
      covered.forEach((element) => element.removeAttribute('inert'));
      document.removeEventListener('fullscreenchange', onChange);
      document.removeEventListener('keydown', onKey);
    };
  }, [isFull, exit]);

  // Also when the page changes.
  useEffect(() => exit, [exit]);

  return { isFull, enter, exit };
}
