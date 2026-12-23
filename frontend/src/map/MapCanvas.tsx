import { memo, useEffect, useEffectEvent, useId, useMemo, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import { zoneLoad, zoneName, type Campus, type CampusFeature, type Spot } from '../api/parking';
import type { SpotRoute } from '../api/search';
import { Icon, type IconName } from '../components/Icon';
import { PRIMARY_BUTTON } from '../components/buttons';
import { useMediaQuery } from '../lib/useMediaQuery';
import {
  SPOT_LENGTH,
  SPOT_WIDTH,
  centroid,
  lotAt,
  spotAt,
  toPoints,
  type MapLot,
  type MapSpot,
  type MapZone,
  type Point,
} from './geometry';
import { StatusGlyph, TypeGlyph } from './glyphs';
import { CampusPicture } from './CampusDepth';
import { LegendChip } from './LegendChip';
import { LOAD_STYLE, STATUS_STYLE, loadLevel } from './status';
import { usePanZoom } from './usePanZoom';

interface Props {
  campus: Campus;
  lots: MapLot[];
  selectedId: number | null;
  onSelect: (spot: Spot | null) => void;
  /** The way from the entrance to the recommended spot. */
  route: SpotRoute | null;
  /** A search or a typed request is open: beside or below the campus (see `mapPanel`). */
  hasPanel: boolean;
  isFull: boolean;
  onFull: (isFull: boolean) => void;
  /** Starts the search from the fullscreen map; undefined while it cannot start. */
  onFindBest: (() => void) | undefined;
}

/** Space the details panel takes from the right of the map (see Sheet), in pixels. */
const PANEL_WIDTH = 360;
/** On phones: the share of the screen above the sheet, and the height of the top bar. */
const ABOVE_SHEET = 0.4;
const TOP_BAR = 56;
/** The rows of buttons over the map, in pixels. */
const BUTTON_ROW = 60;
/** In fullscreen on phones: the share of the screen that a search covers (see `mapPanel`). */
const PANEL_SHARE = 0.45;
const WIDE_SCREEN = '(min-width: 768px)';
/** Pixels on the screen per meter: further in, the picture only gets blurred. */
const MAX_SCALE = 20;

export function MapCanvas({
  campus,
  lots,
  selectedId,
  onSelect,
  route,
  hasPanel,
  isFull,
  onFull,
  onFindBest,
}: Props) {
  const { t } = useTranslation();
  const zones = useMemo(() => lots.flatMap((l) => l.zones), [lots]);
  // The campus never changes while the app runs, so a refresh of the statuses must not create
  // new bounds: that would redo the whole view.
  const [minX, minY, maxX, maxY] = campus.bounds;
  const bounds = useMemo(
    () => ({ x: minX, y: minY, width: maxX - minX, height: maxY - minY }),
    [minX, minY, maxX, maxY],
  );

  const isPhone = !useMediaQuery(WIDE_SCREEN);
  const right = hasPanel && !isPhone ? PANEL_WIDTH : 0;
  const { setElement, endGesture, handlers, ...map } = usePanZoom(bounds, MAX_SCALE, {
    top: isPhone || isFull ? BUTTON_ROW : 0,
    right,
    bottom: !isFull ? 0 : isPhone && hasPanel ? window.innerHeight * PANEL_SHARE : BUTTON_ROW,
  });
  const { scale, x, y } = map.view;
  const isLegendOpen = !isFull && map.size.width >= WIDE_MAP;

  /** Move the map if the details panel is going to cover the spot. */
  const keepVisible = (spot: Spot) => {
    const wide = window.matchMedia(WIDE_SCREEN).matches;
    const overlapX = (spot.x + SPOT_LENGTH) * scale + x - (map.size.width - PANEL_WIDTH);
    const visible = window.innerHeight * ABOVE_SHEET - (isFull ? 0 : TOP_BAR);
    const overlapY = (spot.y + SPOT_LENGTH) * scale + y - visible;
    if (wide && overlapX > 0) map.moveBy(-overlapX, 0);
    else if (!wide && overlapY > 0) map.moveBy(0, -overlapY);
  };

  /** The whole lot, with room above it for its label. */
  const zoomToLot = ({ box }: MapLot) =>
    map.zoomTo({ x: box.x - 4, y: box.y - 16, width: box.width + 8, height: box.height + 20 });

  /** A spot selected outside the map (the alternative of a taken one) may be off the screen. */
  const reveal = useEffectEvent(() => {
    const lot = lots.find((l) => l.zones.some((z) => z.spots.some((s) => s.id === selectedId)));
    const spot = zones.flatMap((z) => z.spots).find((s) => s.id === selectedId);
    if (!lot || !spot) return;
    const [left, top] = [spot.x * scale + x, spot.y * scale + y];
    const isOff = left < 0 || top < 0 || left > map.size.width || top > map.size.height;
    if (!map.showsSpots || isOff) zoomToLot(lot);
  });
  useEffect(() => reveal(), [selectedId]);

  const showAll = useEffectEvent(map.showAll);
  const routeSpotId = route?.spot_id;
  useEffect(() => {
    if (routeSpotId !== undefined) showAll();
  }, [routeSpotId]);

  const onTap = (point: Point) => {
    const spot = map.showsSpots ? spotAt(zones, point) : undefined;
    onSelect(spot ?? null);
    if (spot) {
      keepVisible(spot);
      return;
    }
    const lot = lotAt(lots, point);
    if (lot && !map.showsSpots) zoomToLot(lot);
  };
  const byKind = (kind: CampusFeature['kind']) => campus.features.filter((f) => f.kind === kind);

  return (
    <div className="relative min-h-0 flex-1 overflow-hidden max-md:min-h-72">
      <svg
        ref={setElement}
        role="group"
        aria-label={t('map.area')}
        className="absolute inset-0 size-full cursor-grab touch-none select-none active:cursor-grabbing"
        {...handlers}
        onPointerUp={(e) => {
          const point = endGesture(e);
          if (point) onTap(point);
        }}
      >
        {map.ready && (
          <g
            className={
              map.animated
                ? 'transition-transform duration-500 ease-soft motion-reduce:transition-none'
                : undefined
            }
            style={{ transform: `translate(${x}px, ${y}px) scale(${scale})` }}
          >
            <CampusPicture bounds={bounds} />
            {lots.map((mapLot) => (
              <LotShape
                key={mapLot.lot.id}
                mapLot={mapLot}
                showsSpots={map.showsSpots}
                detailed={map.isDetailed}
                scale={scale}
              />
            ))}
            {route && <Route key={route.spot_id} path={route.path} scale={scale} />}
            {byKind('entrance').map((gate) => (
              <Entrance key={gate.code} gate={gate} scale={scale} />
            ))}
            <SelectionFrame
              zones={zones}
              selectedId={selectedId ?? route?.spot_id ?? null}
              glows={route !== null && (selectedId ?? route.spot_id) === route.spot_id}
              scale={scale}
            />
            {lots.map((mapLot) => (
              <LotLabel
                key={mapLot.lot.id}
                mapLot={mapLot}
                scale={scale}
                isCompact={map.showsSpots}
                isNarrow={map.size.width - right < NARROW_MAP}
                minX={(4 - x) / scale}
                onOpen={() => zoomToLot(mapLot)}
              />
            ))}
          </g>
        )}
      </svg>
      {isFull && (
        <ul
          aria-label={t('map.lots')}
          className={`absolute top-[calc(0.75rem+env(safe-area-inset-top))] left-[calc(0.75rem+env(safe-area-inset-left))] flex gap-1.5 md:left-17 ${
            // Next to a panel a tablet has no room for them; the labels on the map say the same.
            hasPanel || selectedId !== null ? 'md:max-lg:hidden' : ''
          }`}
        >
          {lots.map((mapLot) => (
            <li key={mapLot.lot.id}>
              <LotChip mapLot={mapLot} onOpen={() => zoomToLot(mapLot)} />
            </li>
          ))}
        </ul>
      )}
      <div
        className={`absolute top-[calc(0.75rem+env(safe-area-inset-top))] right-[calc(0.75rem+env(safe-area-inset-right))] transition-[right] duration-200 ${
          hasPanel || selectedId !== null ? 'md:right-90' : ''
        }`}
      >
        <MapButton
          icon={isFull ? 'exitFullscreen' : 'fullscreen'}
          label={t(isFull ? 'map.exitFullscreen' : 'map.fullscreen')}
          onClick={() => onFull(!isFull)}
        />
      </div>
      <div
        className={`absolute flex gap-2 md:top-[calc(0.75rem+env(safe-area-inset-top))] md:right-auto md:left-[calc(0.75rem+env(safe-area-inset-left))] md:flex-col ${
          isFull
            ? 'top-[calc(4.25rem+env(safe-area-inset-top))] right-[calc(0.75rem+env(safe-area-inset-right))] flex-col'
            : 'top-3 right-17'
        }`}
      >
        <MapButton icon="plus" label={t('map.zoomIn')} onClick={() => map.zoomBy(1.6)} />
        <MapButton
          icon="minus"
          label={t('map.zoomOut')}
          onClick={() => map.zoomBy(1 / 1.6)}
          disabled={map.isWhole}
        />
        <MapButton
          icon="map"
          label={t('map.showAll')}
          onClick={map.showAll}
          disabled={map.isWhole}
        />
      </div>
      <div
        className={`absolute bottom-[calc(0.75rem+env(safe-area-inset-bottom))] left-[calc(0.75rem+env(safe-area-inset-left))] flex items-end gap-2 max-md:right-3 max-md:justify-between ${
          !isFull || hasPanel || selectedId !== null ? 'max-md:hidden' : ''
        }`}
      >
        <LegendChip key={String(isLegendOpen)} startsOpen={isLegendOpen} />
        {isFull && (
          <button
            type="button"
            disabled={!onFindBest}
            onClick={onFindBest}
            className={`${PRIMARY_BUTTON} whitespace-nowrap shadow-float max-sm:px-3`}
          >
            <Icon name="route" />
            {t('search.findBest')}
          </button>
        )}
      </div>
      {!isFull && map.isWhole && !route && map.size.height >= ROOM_FOR_COUNTS && (
        <div className="absolute inset-x-3 bottom-2 grid gap-1.5 text-xs md:hidden">
          <ul className="grid grid-cols-3 gap-1.5">
            {lots.map((mapLot) => (
              <li key={mapLot.lot.id}>
                <button
                  type="button"
                  onClick={() => zoomToLot(mapLot)}
                  className="card h-full w-full rounded-control p-1.5 leading-tight"
                >
                  <span className="block font-bold">{mapLot.lot.code}</span>
                  {t('map.free', { count: mapLot.lot.free })}
                </button>
              </li>
            ))}
          </ul>
          <p className="text-fg-muted">{t('map.hint')}</p>
        </div>
      )}
    </div>
  );
}

/** The load of a lot over the fullscreen map; opens the lot. */
function LotChip({ mapLot: { lot }, onOpen }: { mapLot: MapLot; onOpen: () => void }) {
  const { t, i18n } = useTranslation();
  const load = zoneLoad(lot);
  const name = zoneName(lot, i18n.language);
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={t('map.lotLabel', { name, load, free: lot.free, total: lot.total })}
      className="glass-panel flex h-11 items-center gap-1.5 rounded-control px-2 text-sm font-bold sm:px-3"
    >
      <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5 shrink-0 -rotate-90">
        <circle cx={10} cy={10} r={8} fill="none" strokeWidth={3} className="stroke-line" />
        <circle
          cx={10}
          cy={10}
          r={8}
          fill="none"
          strokeWidth={3}
          pathLength={100}
          strokeDasharray={`${load} 100`}
          className={LOAD_STYLE[loadLevel(load)].ring}
        />
      </svg>
      {t('common.percentOf', { code: lot.code, value: load })}
    </button>
  );
}

/**
 * From afar a lot is filled with the color of its load. Zoomed in, it shows its sections and
 * their spots instead.
 */
function LotShape({
  mapLot,
  showsSpots,
  detailed,
  scale,
}: {
  mapLot: MapLot;
  showsSpots: boolean;
  detailed: boolean;
  scale: number;
}) {
  const level = loadLevel(zoneLoad(mapLot.lot));
  return (
    <g>
      {!showsSpots && <LotDepth outline={mapLot.outline} />}
      <polygon
        points={toPoints(mapLot.outline)}
        strokeWidth={Math.min(0.8, 3 / scale)}
        strokeLinejoin="round"
        className={showsSpots ? 'fill-map-zone/55 stroke-line' : LOAD_STYLE[level].shape}
      />
      {showsSpots &&
        mapLot.zones.map((mapZone) => (
          <g key={mapZone.zone.id} className="animate-fade">
            <polygon
              points={toPoints(mapZone.outline)}
              fill="none"
              strokeWidth={0.25}
              strokeDasharray="1 1"
              className="stroke-fg-muted"
            />
            <SpotLayer spots={mapZone.spots} angle={mapZone.angle} detailed={detailed} />
            {detailed && <CountdownLayer spots={mapZone.spots} />}
            <SectionCode mapZone={mapZone} scale={scale} />
          </g>
        ))}
    </g>
  );
}

/** From afar a lot is a thin slab: its edge below it, and a soft shadow on the ground. */
function LotDepth({ outline }: { outline: Point[] }) {
  const points = toPoints(outline);
  return (
    <g aria-hidden="true" strokeLinejoin="round">
      {[3.4, 2.6, 1.8].map((d) => (
        <polygon
          key={d}
          points={points}
          transform={`translate(${d * 0.6} ${d})`}
          strokeWidth={1}
          className="fill-map-shadow/18 stroke-map-shadow/18"
        />
      ))}
      <polygon
        points={points}
        transform="translate(0.4 1)"
        strokeWidth={0.8}
        className="fill-map-shadow/60 stroke-map-shadow/60"
      />
      <polygon points={points} className="fill-map-zone/35" />
    </g>
  );
}

function SectionCode({ mapZone: { zone, outline }, scale }: { mapZone: MapZone; scale: number }) {
  const { t } = useTranslation();
  if (outline.length < 3) return null;
  const fontSize = Math.min(3, 12 / scale);
  // In the middle of the section: on its aisle, where no spot is.
  const at = centroid(outline);
  return (
    <text
      x={at.x}
      y={at.y}
      fontSize={fontSize}
      textAnchor="middle"
      dominantBaseline="middle"
      paintOrder="stroke"
      strokeWidth={fontSize * 0.3}
      strokeLinejoin="round"
      className="fill-fg stroke-surface-raised font-bold"
      aria-hidden="true"
    >
      {t('common.percentOf', { code: zone.code, value: zoneLoad(zone) })}
    </text>
  );
}

/** Name and load of a lot, and a focusable button for keyboard users. */
/**
 * Where the overview label of a lot goes, so that the labels of the lots close to each other
 * do not overlap: the West lot has the main building on its left, the Central lot space on
 * its right.
 */
const LABEL_PLACE: Record<string, 'left' | 'right' | 'center'> = { W: 'left', C: 'right' };

/** On a map narrower than this, in pixels, the overview labels are short. */
const NARROW_MAP = 640;
/** On a map at least this wide the legend beside the campus starts open. */
const WIDE_MAP = 1000;

/** In pixels: there the West and the Central lot are too close for two rings side by side. */
const NARROW_SHIFT: Record<string, number> = { W: -12, C: 12 };

/** A map at least this high, in pixels, has room for the free spots of each lot below it. */
const ROOM_FOR_COUNTS = 440;

const canvas = typeof document === 'undefined' ? null : document.createElement('canvas');

/** Width of a text in pixels, in the font of the page. */
function textWidth(text: string, size: number, weight: number): number {
  const context = canvas?.getContext('2d');
  if (!context) return text.length * size * 0.62;
  context.font = `${weight} ${size}px ${getComputedStyle(document.body).fontFamily}`;
  return context.measureText(text).width;
}

function LotLabel({
  mapLot: { lot, outline, box },
  scale,
  isCompact,
  isNarrow,
  minX,
  onOpen,
}: {
  mapLot: MapLot;
  scale: number;
  /** Zoomed in: a small label above the lot, so the spots stay visible. */
  isCompact: boolean;
  /** A phone: no room for the names beside the lots. */
  isNarrow: boolean;
  /** The left edge of the screen on the map: no label starts before it. */
  minX: number;
  onOpen: () => void;
}) {
  const { t, i18n } = useTranslation();
  const load = zoneLoad(lot);
  const name = zoneName(lot, i18n.language);
  const ring = LOAD_STYLE[loadLevel(load)].ring;
  // Sizes in pixels on the screen, whatever the zoom.
  const px = (pixels: number) => pixels / scale;
  const isSmall = !isCompact && isNarrow;
  const percent = t('common.percent', { value: load });
  const lines = isSmall
    ? []
    : isCompact
      ? [{ text: name, weight: 700 }]
      : [
          { text: name, weight: 700 },
          { text: t('map.free', { count: lot.free }), weight: 500 },
        ];
  const radius = isCompact ? 13 : isSmall ? 17 : 20;
  const pad = isSmall ? 4 : 7;
  const textSize = Math.max(0, ...lines.map((l) => textWidth(l.text, 12, l.weight)));
  const width = px(pad * 2 + radius * 2 + (lines.length ? textSize + 14 : 0));
  const height = px(pad * 2 + radius * 2);
  const place = isCompact ? 'above' : isSmall ? 'center' : (LABEL_PLACE[lot.code] ?? 'center');
  const middle = centroid(outline);
  const gap = px(8);
  const center = {
    above: { x: box.x + box.width / 2, y: box.y - height / 2 - gap },
    left: { x: Math.max(box.x - width / 2 - gap, minX + width / 2), y: middle.y },
    right: { x: box.x + box.width + width / 2 + gap, y: middle.y },
    center: { x: middle.x + px(NARROW_SHIFT[lot.code] ?? 0), y: middle.y },
  }[place];
  const ringAt = { cx: center.x - width / 2 + px(pad + radius), cy: center.y };
  const stroke = px(isCompact ? 3 : 4);

  return (
    <g>
      <g aria-hidden="true" pointerEvents="none">
        <rect
          x={center.x - width / 2}
          y={center.y - height / 2}
          width={width}
          height={height}
          rx={isSmall ? height / 2 : px(14)}
          strokeWidth={px(1)}
          className="fill-surface-floating/95 stroke-line"
        />
        <circle
          {...ringAt}
          r={px(radius) - stroke / 2}
          fill="none"
          strokeWidth={stroke}
          className="stroke-line"
        />
        <circle
          {...ringAt}
          r={px(radius) - stroke / 2}
          fill="none"
          strokeWidth={stroke}
          pathLength={100}
          strokeDasharray={`${load} 100`}
          transform={`rotate(-90 ${ringAt.cx} ${ringAt.cy})`}
          className={ring}
        />
        <text
          x={ringAt.cx}
          y={ringAt.cy}
          fontSize={px(isCompact ? 8 : 11)}
          fontWeight={700}
          textAnchor="middle"
          dominantBaseline="central"
          className="fill-fg"
        >
          {percent}
        </text>
        {lines.map((line, i) => (
          <text
            key={i}
            x={ringAt.cx + px(radius + 8)}
            y={center.y + px((i - (lines.length - 1) / 2) * 17)}
            fontSize={px(12)}
            fontWeight={line.weight}
            dominantBaseline="central"
            className="fill-fg"
          >
            {line.text}
          </text>
        ))}
      </g>
      {/* Keyboard access only; pointers are handled by the tap handler of the map. */}
      <polygon
        points={toPoints(outline)}
        fill="transparent"
        strokeWidth={px(3)}
        className="outline-none focus-visible:stroke-accent"
        pointerEvents="none"
        role="button"
        tabIndex={0}
        aria-label={t('map.lotLabel', { name, load, free: lot.free, total: lot.total })}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' && e.key !== ' ') return;
          e.preventDefault();
          onOpen();
        }}
      />
    </g>
  );
}

function Entrance({ gate, scale }: { gate: CampusFeature; scale: number }) {
  const [[gx, gy]] = gate.points;
  const r = Math.max(3, 9 / scale);
  return (
    <g aria-hidden="true" pointerEvents="none">
      <circle
        cx={gx}
        cy={gy}
        r={r}
        strokeWidth={r * 0.3}
        className="fill-accent stroke-surface-raised"
      />
      <path
        d={`M ${gx - r * 0.45} ${gy - r * 0.2} L ${gx} ${gy + r * 0.35} L ${gx + r * 0.45} ${gy - r * 0.2}`}
        fill="none"
        strokeWidth={r * 0.22}
        strokeLinecap="round"
        strokeLinejoin="round"
        className="stroke-accent-fg"
      />
    </g>
  );
}

/** Same spots drawn the same way: a refresh that changed nothing in a section skips it. */
function sameSpots(a: MapSpot[], b: MapSpot[]): boolean {
  return (
    a === b ||
    (a.length === b.length &&
      a.every((s, i) => {
        const o = b[i];
        return (
          s.id === o.id &&
          s.status === o.status &&
          s.type === o.type &&
          s.leaving_at === o.leaving_at &&
          s.x === o.x &&
          s.y === o.y &&
          s.angle === o.angle
        );
      }))
  );
}

/** Skipped while panning: redrawn only when a status or the level of detail changes. */
const SpotLayer = memo(
  function SpotLayer({
    spots,
    angle,
    detailed,
  }: {
    spots: MapSpot[];
    angle: number;
    detailed: boolean;
  }) {
    return (
      <g aria-hidden="true">
        {spots.map((spot) => (
          <g key={spot.id}>
            {spot.outline ? (
              <>
                {/* The stall painted in the picture, a little inside its lines so they show. */}
                <polygon
                  points={toPoints(scaled(spot.outline, spot, 0.86))}
                  strokeWidth={0.15}
                  strokeLinejoin="round"
                  className={STATUS_STYLE[spot.status].fill}
                />
                {spot.status === 'leaving_soon' && (
                  <polygon
                    points={toPoints(scaled(spot.outline, spot, 1.06))}
                    strokeWidth={0.45}
                    strokeLinejoin="round"
                    className="animate-pulse-ring fill-none stroke-status-predicted"
                  />
                )}
                {spot.type === 'vip' && (
                  <polygon
                    data-vip
                    points={toPoints(scaled(spot.outline, spot, 0.98))}
                    strokeWidth={0.35}
                    strokeLinejoin="round"
                    className="fill-none stroke-vip"
                  />
                )}
              </>
            ) : (
              <SpotRect spot={spot} angle={angle} />
            )}
            <g
              transform={`translate(${spot.x} ${spot.y}) rotate(${spot.angle ?? angle}) scale(${labelScale(spot)})`}
            >
              {detailed && (
                <g className={STATUS_STYLE[spot.status].text}>
                  <TypeGlyph type={spot.type} x={-2.1} y={-0.6} size={1.2} />
                  {!spot.leaving_at && (
                    <StatusGlyph status={spot.status} x={-0.75} y={-0.7} size={1.4} />
                  )}
                  <text
                    x={1.35}
                    y={0.35}
                    fontSize={0.95}
                    textAnchor="middle"
                    className="fill-current font-bold"
                  >
                    {spot.code.split('-')[1]}
                  </text>
                </g>
              )}
            </g>
          </g>
        ))}
      </g>
    );
  },
  (before, after) =>
    before.angle === after.angle &&
    before.detailed === after.detailed &&
    sameSpots(before.spots, after.spots),
);

/** A spot of the usual size, where no stall is painted for it. */
function SpotRect({ spot, angle }: { spot: MapSpot; angle: number }) {
  return (
    <g transform={`translate(${spot.x} ${spot.y}) rotate(${spot.angle ?? angle})`}>
      <rect
        x={-2.3}
        y={-1.1}
        width={4.6}
        height={2.2}
        rx={0.35}
        strokeWidth={0.2}
        className={STATUS_STYLE[spot.status].fill}
      />
      {spot.type === 'vip' && (
        // A frame around the status color, so VIP spots stand out at every zoom level.
        <rect
          data-vip
          x={-2.5}
          y={-1.3}
          width={5}
          height={2.6}
          rx={0.5}
          strokeWidth={0.35}
          className="fill-none stroke-vip"
        />
      )}
    </g>
  );
}

/**
 * The symbols and the number of a spot are laid out for 4.6 × 2.2 m; in a smaller painted stall
 * they shrink to fit it.
 */
function labelScale(spot: MapSpot): number {
  if (!spot.outline) return 1;
  const [a, b, c, d] = spot.outline;
  const length = (Math.hypot(b.x - a.x, b.y - a.y) + Math.hypot(c.x - d.x, c.y - d.y)) / 2;
  // The area of the stall over its length: the distance between its two painted lines.
  const area =
    Math.abs(
      spot.outline.reduce((sum, p, i) => {
        const q = spot.outline![(i + 1) % 4];
        return sum + p.x * q.y - q.x * p.y;
      }, 0),
    ) / 2;
  const width = area / (length || 1);
  return Math.min(1, (length * 0.86) / 4.6, (width * 0.86) / 2.2);
}

/** The points moved toward (`factor` < 1) or away from the center of the spot. */
const scaled = (outline: Point[], center: Point, factor: number) =>
  outline.map((p) => ({
    x: center.x + (p.x - center.x) * factor,
    y: center.y + (p.y - center.y) * factor,
  }));

/** The minutes left, instead of the symbol, on spots that become free soon. */
function CountdownLayer({ spots }: { spots: Spot[] }) {
  const { now } = useVirtualClock();
  if (!now) return null;
  return (
    <g aria-hidden="true" className={STATUS_STYLE.leaving_soon.text}>
      {spots.map(({ id, x, y, leaving_at }) => {
        if (!leaving_at) return null;
        const minutes = Math.round((Date.parse(leaving_at) - now.getTime()) / 60_000);
        return (
          <text
            key={id}
            data-minutes
            x={x}
            y={y + 0.35}
            fontSize={1.1}
            textAnchor="middle"
            className="fill-current font-bold"
          >
            {Math.max(minutes, 0)}′
          </text>
        );
      })}
    </g>
  );
}

/**
 * The way draws itself from the gate to the spot; after that its dashes keep moving there.
 * Outlined, so it stands out from the picture and the spots in both themes.
 */
function Route({ path, scale }: { path: SpotRoute['path']; scale: number }) {
  const id = useId();
  const end = path[path.length - 1];
  const width = Math.min(1.6, 6 / scale);
  const line = {
    points: toPoints(path),
    fill: 'none',
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
  } as const;
  const drawn = { ...line, pathLength: 1, strokeDasharray: 1, className: 'animate-draw' };
  const ring = { cx: end.x, cy: end.y, r: Math.max(3, 14 / scale), fill: 'none' };
  return (
    <g data-route pointerEvents="none">
      {/* The part of the way that is drawn so far. */}
      <mask id={id} maskUnits="userSpaceOnUse" x={-1000} y={-1000} width={3000} height={3000}>
        <polyline {...drawn} strokeWidth={width * 2} stroke="white" />
      </mask>
      <polyline
        {...drawn}
        strokeWidth={width * 1.9}
        className="animate-draw stroke-surface-floating"
      />
      <g mask={`url(#${id})`}>
        <polyline
          {...line}
          strokeWidth={width}
          strokeLinecap="butt"
          strokeDasharray={`${width * 3} ${width * 2}`}
          style={{ '--dash': `${width}px` } as CSSProperties}
          className="animate-march stroke-accent"
        />
      </g>
      <g className="animate-fade" style={{ animationDelay: '900ms' }}>
        <circle {...ring} strokeWidth={width * 2.6} className="animate-glow stroke-accent" />
        <circle {...ring} strokeWidth={width * 0.6} className="stroke-surface-floating" />
      </g>
    </g>
  );
}

function SelectionFrame({
  zones,
  selectedId,
  glows,
  scale,
}: {
  zones: MapZone[];
  selectedId: number | null;
  /** The recommended spot has a soft light around it. */
  glows: boolean;
  scale: number;
}) {
  const zone = zones.find((z) => z.spots.some((s) => s.id === selectedId));
  const spot = zone?.spots.find((s) => s.id === selectedId);
  if (!zone || !spot) return null;
  const strokeWidth = Math.min(0.5, 4 / scale);
  if (spot.outline) {
    const frame = {
      points: toPoints(scaled(spot.outline, spot, 1.08)),
      fill: 'none',
      strokeLinejoin: 'round',
    } as const;
    return (
      <g pointerEvents="none">
        {glows && (
          <>
            <polygon {...frame} strokeWidth={2.4} className="animate-glow stroke-accent" />
            <polygon {...frame} strokeWidth={1.2} className="animate-glow stroke-brand-200" />
          </>
        )}
        <polygon {...frame} strokeWidth={strokeWidth} className="stroke-fg" />
      </g>
    );
  }
  return (
    <rect
      transform={`translate(${spot.x} ${spot.y}) rotate(${spot.angle ?? zone.angle})`}
      x={-SPOT_LENGTH / 2}
      y={-SPOT_WIDTH / 2}
      width={SPOT_LENGTH}
      height={SPOT_WIDTH}
      rx={0.5}
      fill="none"
      strokeWidth={strokeWidth}
      className="stroke-fg"
    />
  );
}

export function MapButton(props: {
  icon: IconName;
  label: string;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      aria-label={props.label}
      title={props.label}
      onClick={props.onClick}
      disabled={props.disabled}
      className="glass-panel flex size-11 items-center justify-center rounded-control hover:text-accent disabled:text-fg-muted"
    >
      <Icon name={props.icon} />
    </button>
  );
}
