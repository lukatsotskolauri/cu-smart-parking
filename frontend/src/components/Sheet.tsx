import { useRef, useState, type PointerEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Icon } from './Icon';
import { ICON_BUTTON } from './buttons';

/** Dragged further down than this, in pixels, the sheet closes; else it moves back. */
const CLOSE_DISTANCE = 90;

interface Props {
  titleId: string;
  /** The heading, with the id `titleId`. */
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Details next to the map: on phones a sheet from the bottom of the screen that is closed by
 * swiping its top down, on larger screens a panel on the right. The map stays usable.
 */
export function Sheet({ titleId, title, onClose, children }: Props) {
  const { t } = useTranslation();
  const start = useRef<number | null>(null);
  const [offset, setOffset] = useState(0);

  const onPointerDown = (e: PointerEvent<HTMLElement>) => {
    const isSheet = !window.matchMedia('(min-width: 768px)').matches;
    if (!isSheet || (e.target as Element).closest('button')) return;
    start.current = e.clientY;
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent) => {
    if (start.current !== null) setOffset(Math.max(0, e.clientY - start.current));
  };
  const end = (e: PointerEvent) => {
    if (start.current === null) return;
    const distance = e.clientY - start.current;
    start.current = null;
    if (e.type === 'pointerup' && distance > CLOSE_DISTANCE) onClose();
    else setOffset(0);
  };

  return (
    <aside
      aria-labelledby={titleId}
      onKeyDown={(e) => {
        if (e.key !== 'Escape') return;
        e.stopPropagation(); // only the sheet, not the fullscreen map behind it
        onClose();
      }}
      style={offset ? { transform: `translateY(${offset}px)`, transition: 'none' } : undefined}
      className="glass-panel rounded-sheet fixed inset-x-0 bottom-0 z-30 flex max-h-[60dvh] animate-sheet flex-col rounded-b-none transition-transform duration-200 md:absolute md:inset-x-auto md:inset-y-3 md:right-3 md:z-10 md:max-h-none md:w-84 md:animate-panel md:rounded-b-sheet"
    >
      <header
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={end}
        onPointerCancel={end}
        className="shrink-0 touch-none px-4 pt-2 pb-2 select-none md:touch-auto md:pt-3 md:select-auto"
      >
        <span
          aria-hidden="true"
          data-handle
          className="mx-auto mb-1 block h-1.5 w-11 rounded-full bg-line md:hidden"
        />
        <div className="flex items-center justify-between gap-3">
          {title}
          <button
            type="button"
            onClick={onClose}
            aria-label={t('common.close')}
            className={`-mr-2 ${ICON_BUTTON}`}
          >
            <Icon name="close" />
          </button>
        </div>
      </header>
      <div className="min-h-0 overflow-y-auto overscroll-contain px-4 pb-[calc(1rem+env(safe-area-inset-bottom))]">
        {children}
      </div>
    </aside>
  );
}
