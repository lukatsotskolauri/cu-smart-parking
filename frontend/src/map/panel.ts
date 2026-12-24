/**
 * The cards of a search or a typed request. From tablets on they float over the right side of the
 * map, which moves the campus out of their way; on phones they stand below the map, or at the
 * bottom of the screen while the map is in fullscreen.
 */
export const mapPanel = (isFull: boolean) =>
  `grid shrink-0 animate-enter content-start gap-3 overflow-y-auto p-4 md:absolute md:top-3 md:right-3 md:z-10 md:max-h-[calc(100%-1.5rem)] md:w-84 md:animate-panel md:glass-panel md:rounded-sheet ${
    isFull
      ? 'max-md:absolute max-md:inset-x-0 max-md:bottom-0 max-md:z-10 max-md:max-h-[45dvh] max-md:animate-sheet max-md:rounded-t-sheet max-md:pb-[calc(1rem+env(safe-area-inset-bottom))] max-md:glass-panel'
      : 'max-md:border-t max-md:border-line max-md:bg-surface-raised'
  }`;
