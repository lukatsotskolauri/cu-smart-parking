import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import type { Box, Point } from './geometry';

/** screen = world * scale + offset, in CSS pixels. */
export interface View {
  scale: number;
  x: number;
  y: number;
}

const MAX_SCALE = 40;
/** A pointer that moves less than this (in pixels) is a tap, not a drag. */
const TAP_DISTANCE = 6;

/** On phones the zoom buttons are in a row above the map (see MapCanvas). */
const topInset = (width: number) => (width < 640 ? 60 : 0);

/** The largest view that shows the whole box, centered on the screen. */
function fit(box: Box, width: number, height: number): View {
  const inset = topInset(width);
  const free = Math.max(1, height - inset);
  const scale = Math.min(width / box.width, free / box.height);
  return {
    scale,
    x: (width - box.width * scale) / 2 - box.x * scale,
    y: inset + (free - box.height * scale) / 2 - box.y * scale,
  };
}

/** Pan and zoom with mouse, wheel, touch and pinch. */
export function usePanZoom(bounds: Box, maxScale = MAX_SCALE) {
  const [element, setElement] = useState<SVGSVGElement | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  /** null = the whole map; stays correct when the window changes size. */
  const [view, setView] = useState<View | null>(null);
  const [animated, setAnimated] = useState(false);
  const pointers = useRef(new Map<number, Point>());
  const gesture = useRef({ start: { x: 0, y: 0 }, isTap: false });

  useEffect(() => {
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width, height });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [element]);

  const whole = useMemo(
    () => fit(bounds, Math.max(size.width, 1), Math.max(size.height, 1)),
    [bounds, size],
  );

  const change = useCallback(
    (update: (view: View) => View, animate: boolean) => {
      setAnimated(animate);
      setView((old) => {
        const next = update(old ?? whole);
        if (next.scale <= whole.scale * 1.001) return null;
        // Keep the middle of the screen inside the map.
        const limit = (offset: number, screen: number, start: number, length: number) =>
          Math.min(
            screen / 2 - start * next.scale,
            Math.max(screen / 2 - (start + length) * next.scale, offset),
          );
        return {
          scale: next.scale,
          x: limit(next.x, size.width, bounds.x, bounds.width),
          y: limit(next.y, size.height, bounds.y, bounds.height),
        };
      });
    },
    [bounds, size, whole],
  );

  /** Zoom while keeping the map point under (x, y) in place. */
  const zoomAt = useCallback(
    (factor: number, x: number, y: number, animate: boolean) =>
      change((v) => {
        const scale = Math.min(maxScale, Math.max(whole.scale, v.scale * factor));
        const ratio = scale / v.scale;
        return { scale, x: x - (x - v.x) * ratio, y: y - (y - v.y) * ratio };
      }, animate),
    [change, whole, maxScale],
  );

  useEffect(() => {
    if (!element) return;
    // React registers wheel listeners as passive, which cannot stop the page from scrolling.
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const { left, top } = element.getBoundingClientRect();
      const pixels = e.deltaMode === WheelEvent.DOM_DELTA_LINE ? e.deltaY * 20 : e.deltaY;
      zoomAt(Math.exp(-pixels * 0.002), e.clientX - left, e.clientY - top, false);
    };
    element.addEventListener('wheel', onWheel, { passive: false });
    return () => element.removeEventListener('wheel', onWheel);
  }, [element, zoomAt]);

  const position = (e: PointerEvent): Point => {
    const { left, top } = e.currentTarget.getBoundingClientRect();
    return { x: e.clientX - left, y: e.clientY - top };
  };

  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const point = position(e);
    pointers.current.set(e.pointerId, point);
    gesture.current = { start: point, isTap: pointers.current.size === 1 };
  };

  const onPointerMove = (e: PointerEvent) => {
    const before = pointers.current.get(e.pointerId);
    if (!before) return;
    const point = position(e);
    const { start } = gesture.current;
    if (Math.hypot(point.x - start.x, point.y - start.y) > TAP_DISTANCE) {
      gesture.current.isTap = false;
    }
    if (gesture.current.isTap) return;

    const other = [...pointers.current].find(([id]) => id !== e.pointerId)?.[1];
    pointers.current.set(e.pointerId, point);
    if (!other) {
      change((v) => ({ ...v, x: v.x + point.x - before.x, y: v.y + point.y - before.y }), false);
      return;
    }
    // Pinch: zoom around the middle of the two fingers, and follow it.
    const distance = (p: Point) => Math.max(1, Math.hypot(p.x - other.x, p.y - other.y));
    const factor = distance(point) / distance(before);
    zoomAt(factor, (before.x + other.x) / 2, (before.y + other.y) / 2, false);
    change(
      (v) => ({ ...v, x: v.x + (point.x - before.x) / 2, y: v.y + (point.y - before.y) / 2 }),
      false,
    );
  };

  /** Returns the map coordinates if the gesture was a tap. */
  const endGesture = (e: PointerEvent): Point | null => {
    if (!pointers.current.delete(e.pointerId) || !gesture.current.isTap) return null;
    gesture.current.isTap = false;
    const { x, y } = position(e);
    const { scale, x: offsetX, y: offsetY } = view ?? whole;
    return { x: (x - offsetX) / scale, y: (y - offsetY) / scale };
  };

  const onPointerCancel = (e: PointerEvent) => {
    pointers.current.delete(e.pointerId);
    gesture.current.isTap = false;
  };

  return {
    setElement,
    ready: size.width > 0,
    view: view ?? whole,
    size,
    animated,
    isWhole: view === null,
    /** Zoomed into a lot: its spots are drawn and can be tapped. */
    showsSpots: view !== null && view.scale >= whole.scale * 1.4,
    /** Zoomed in far enough to read the symbols and numbers on the spots. */
    isDetailed: view !== null && view.scale >= Math.max(5, whole.scale * 1.4),
    showAll: () => change(() => whole, true),
    zoomTo: (box: Box) =>
      change(() => {
        const view = fit(box, size.width, size.height);
        if (view.scale <= maxScale) return view;
        // As close as allowed, around the middle of the box.
        const [cx, cy] = [box.x + box.width / 2, box.y + box.height / 2];
        return {
          scale: maxScale,
          x: size.width / 2 - cx * maxScale,
          y: size.height / 2 - cy * maxScale,
        };
      }, true),
    zoomBy: (factor: number) => zoomAt(factor, size.width / 2, size.height / 2, true),
    moveBy: (dx: number, dy: number) => change((v) => ({ ...v, x: v.x + dx, y: v.y + dy }), true),
    handlers: { onPointerDown, onPointerMove, onPointerCancel },
    endGesture,
  };
}
