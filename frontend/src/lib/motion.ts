/** Animations in CSS stop by themselves (index.css); code that animates has to ask. */
export const prefersReducedMotion = () =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;
