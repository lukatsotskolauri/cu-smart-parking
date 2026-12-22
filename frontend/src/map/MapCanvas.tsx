import { memo, useEffect, useEffectEvent, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import { zoneLoad, zoneName, type Campus, type CampusFeature, type Spot } from '../api/parking';
import type { SpotRoute } from '../api/search';
import { Icon, type IconName } from '../components/Icon';
import {
  SPOT_LENGTH,
  SPOT_WIDTH,
  boxOf,
  centroid,
  fromPairs,
  lotAt,
  spotAt,
  toPoints,
  type MapLot,
  type MapZone,
  type Point,
} from './geometry';
import { StatusGlyph, TypeGlyph } from './glyphs';
import { LOAD_STYLE, STATUS_STYLE, loadLevel } from './status';
import { usePanZoom } from './usePanZoom';

interface Props {
  campus: Campus;
  lots: MapLot[];
  selectedId: number | null;
  onSelect: (spot: Spot | null) => void;
  /** The way from the entrance to the recommended spot. */
  route: SpotRoute | null;
}

/** Space the details panel takes from the map (see SpotPanel), in pixels. */
const PANEL = { width: 340, height: 400 };
const WIDE_SCREEN = '(min-width: 768px)';

export function MapCanvas({ campus, lots, selectedId, onSelect, route }: Props) {
  const { t } = useTranslation();
  const zones = useMemo(() => lots.flatMap((l) => l.zones), [lots]);
  // The campus never changes while the app runs, so a refresh of the statuses must not create
  // new bounds: that would redo the whole view.
  const [minX, minY, maxX, maxY] = campus.bounds;
  const bounds = useMemo(
    // Room for the labels of the gate and the lots at the edges.
    () => ({ x: minX - 8, y: minY - 14, width: maxX - minX + 16, height: maxY - minY + 22 }),
    [minX, minY, maxX, maxY],
  );

  const { setElement, endGesture, handlers, ...map } = usePanZoom(bounds);
  const { scale, x, y } = map.view;

  /** Move the map if the details panel is going to cover the spot. */
  const keepVisible = (spot: Spot) => {
    const wide = window.matchMedia(WIDE_SCREEN).matches;
    const overlapX = (spot.x + SPOT_LENGTH) * scale + x - (map.size.width - PANEL.width);
    const overlapY = (spot.y + SPOT_LENGTH) * scale + y - (map.size.height - PANEL.height);
    if (overlapY <= 0 || (wide && overlapX <= 0)) return;
    if (wide && overlapX < overlapY) map.moveBy(-overlapX, 0);
    else map.moveBy(0, -overlapY);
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
    <div className="relative size-full overflow-hidden">
      <svg
        ref={setElement}
        role="group"
        aria-label={t('map.area')}
        className="size-full cursor-grab touch-none select-none active:cursor-grabbing"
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
                ? 'transition-transform duration-300 motion-reduce:transition-none'
                : undefined
            }
            style={{ transform: `translate(${x}px, ${y}px) scale(${scale})` }}
          >
            <rect {...bounds} className="fill-map-ground" aria-hidden="true" />
            <CampusLayer
              streets={byKind('street')}
              roads={byKind('road')}
              buildings={byKind('building')}
              scale={scale}
            />
            {lots.map((mapLot) => (
              <LotShape
                key={mapLot.lot.id}
                mapLot={mapLot}
                showsSpots={map.showsSpots}
                detailed={map.isDetailed}
                scale={scale}
              />
            ))}
            {route && <Route path={route.path} scale={scale} />}
            {byKind('entrance').map((gate) => (
              <Entrance key={gate.code} gate={gate} scale={scale} />
            ))}
            <SelectionFrame
              zones={zones}
              selectedId={selectedId ?? route?.spot_id ?? null}
              scale={scale}
            />
            {lots.map((mapLot) => (
              <LotLabel
                key={mapLot.lot.id}
                mapLot={mapLot}
                scale={scale}
                isCompact={map.showsSpots}
                isNarrow={map.size.width < NARROW_MAP}
                onOpen={() => zoomToLot(mapLot)}
              />
            ))}
          </g>
        )}
      </svg>
      <div className="absolute top-3 right-3 flex gap-2 sm:flex-col">
        <MapButton icon="plus" label={t('map.zoomIn')} onClick={() => map.zoomBy(1.6)} />
        <MapButton
          icon="minus"
          label={t('map.zoomOut')}
          onClick={() => map.zoomBy(1 / 1.6)}
          disabled={map.isWhole}
        />
        <MapButton
          icon="expand"
          label={t('map.showAll')}
          onClick={map.showAll}
          disabled={map.isWhole}
        />
      </div>
      {map.isWhole && !route && (
        <p className="pointer-events-none absolute bottom-3 left-3 text-xs text-fg-muted md:hidden">
          {t('map.hint')}
        </p>
      )}
    </div>
  );
}

/** Streets, campus roads and buildings: drawn once, they never change. */
const CampusLayer = memo(function CampusLayer({
  streets,
  roads,
  buildings,
  scale,
}: {
  streets: CampusFeature[];
  roads: CampusFeature[];
  buildings: CampusFeature[];
  scale: number;
}) {
  const { i18n } = useTranslation();
  const line = { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' } as const;
  const fontSize = Math.min(4, 13 / scale);
  return (
    <g aria-hidden="true" pointerEvents="none">
      {[...streets, ...roads].map((road) => (
        <polyline
          key={road.code}
          {...line}
          points={toPoints(fromPairs(road.points))}
          strokeWidth={road.width_m ?? 6}
          className={road.kind === 'street' ? 'stroke-map-street' : 'stroke-map-road'}
        />
      ))}
      {buildings.map((building) => {
        const points = fromPairs(building.points);
        // The main building is long: its name goes to the top, clear of the West lot label.
        const center =
          building.code === 'main'
            ? { x: centroid(points).x, y: boxOf(points).y + 22 }
            : centroid(points);
        return (
          <g key={building.code}>
            <polygon
              points={toPoints(points)}
              strokeWidth={0.4}
              className="fill-map-building stroke-line"
            />
            {(building.code === 'main' || scale >= 4) && (
              <text
                x={center.x}
                y={center.y}
                fontSize={building.code === 'main' ? Math.min(6, 16 / scale) : fontSize}
                textAnchor="middle"
                dominantBaseline="middle"
                className="fill-fg-muted font-semibold"
              >
                {zoneName(building, i18n.language)}
              </text>
            )}
          </g>
        );
      })}
      {[...streets, ...roads]
        .filter((r) => r.code === 'pata-saakadze' || r.code === 'aspindza')
        .map((road) => (
          <RoadName key={road.code} road={road} fontSize={fontSize} />
        ))}
    </g>
  );
});

/** Along the longest segment, turned so that it reads from left to right. */
function RoadName({ road, fontSize }: { road: CampusFeature; fontSize: number }) {
  const { i18n } = useTranslation();
  const points = fromPairs(road.points);
  const segments = points.slice(1).map((b, i) => [points[i], b] as const);
  const [a, b] = segments.reduce((best, s) =>
    Math.hypot(s[1].x - s[0].x, s[1].y - s[0].y) >
    Math.hypot(best[1].x - best[0].x, best[1].y - best[0].y)
      ? s
      : best,
  );
  let angle = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
  if (angle > 90) angle -= 180;
  if (angle < -90) angle += 180;
  const [cx, cy] = [(a.x + b.x) / 2, (a.y + b.y) / 2];
  return (
    <text
      transform={`translate(${cx} ${cy}) rotate(${angle})`}
      fontSize={fontSize}
      textAnchor="middle"
      dominantBaseline="middle"
      className="fill-fg font-semibold"
    >
      {zoneName(road, i18n.language)}
    </text>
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
      <polygon
        points={toPoints(mapLot.outline)}
        strokeWidth={Math.min(0.8, 3 / scale)}
        strokeLinejoin="round"
        className={showsSpots ? 'fill-map-zone stroke-line' : LOAD_STYLE[level].shape}
      />
      {showsSpots &&
        mapLot.zones.map((mapZone) => (
          <g key={mapZone.zone.id}>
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

function SectionCode({ mapZone: { zone, outline }, scale }: { mapZone: MapZone; scale: number }) {
  const { t } = useTranslation();
  const [a, b] = outline;
  if (!a || !b) return null;
  const fontSize = Math.min(3, 12 / scale);
  // Before the start of the aisle, so no spot is covered.
  const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const [ux, uy] = [(b.x - a.x) / length, (b.y - a.y) / length];
  const at = { x: a.x - ux * fontSize, y: a.y - uy * fontSize };
  return (
    <text
      x={at.x}
      y={at.y}
      fontSize={fontSize}
      textAnchor="middle"
      dominantBaseline="middle"
      className="fill-fg font-bold"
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
  onOpen,
}: {
  mapLot: MapLot;
  scale: number;
  /** Zoomed in: a small label above the lot, so the spots stay visible. */
  isCompact: boolean;
  /** A phone: no room for the names beside the lots. */
  isNarrow: boolean;
  onOpen: () => void;
}) {
  const { t, i18n } = useTranslation();
  const load = zoneLoad(lot);
  const name = zoneName(lot, i18n.language);
  const style = LOAD_STYLE[loadLevel(load)];
  // Sizes in pixels on the screen, whatever the zoom.
  const px = (pixels: number) => pixels / scale;
  const isSmall = !isCompact && isNarrow;
  const lines = isCompact
    ? [{ text: `${name} · ${t('common.percent', { value: load })}`, size: 12, weight: 700 }]
    : isSmall
      ? [
          { text: t('common.percent', { value: load }), size: 15, weight: 700 },
          { text: t('map.free', { count: lot.free }), size: 10, weight: 600 },
        ]
      : [
          { text: name, size: 12, weight: 600 },
          { text: t('common.percent', { value: load }), size: 20, weight: 700 },
          { text: t('map.free', { count: lot.free }), size: 12, weight: 600 },
        ];
  const width = px(Math.max(...lines.map((l) => textWidth(l.text, l.size, l.weight))) + 16);
  const lineHeights = lines.map((l) => l.size * 1.25);
  const height = px(lineHeights.reduce((a, b) => a + b, 0) + 10);
  const place = isCompact ? 'above' : isSmall ? 'center' : (LABEL_PLACE[lot.code] ?? 'center');
  const middle = centroid(outline);
  const gap = px(8);
  const center = {
    above: { x: box.x + box.width / 2, y: box.y - height / 2 - gap },
    left: { x: box.x - width / 2 - gap, y: middle.y },
    right: { x: box.x + box.width + width / 2 + gap, y: middle.y },
    center: middle,
  }[place];
  let top = center.y - height / 2 + px(5);

  return (
    <g>
      <g aria-hidden="true" pointerEvents="none">
        <rect
          x={center.x - width / 2}
          y={center.y - height / 2}
          width={width}
          height={height}
          rx={px(6)}
          strokeWidth={px(1)}
          className={style.label}
        />
        {lines.map((line, i) => {
          const y = top + px(lineHeights[i] / 2);
          top += px(lineHeights[i]);
          return (
            <text
              key={i}
              x={center.x}
              y={y}
              fontSize={px(line.size)}
              fontWeight={line.weight}
              textAnchor="middle"
              dominantBaseline="central"
              className={style.text}
            >
              {line.text}
            </text>
          );
        })}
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
  const { i18n } = useTranslation();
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
      <text
        x={gx}
        y={gy - r * 1.5}
        fontSize={Math.min(5, 14 / scale)}
        textAnchor="middle"
        className="fill-accent font-bold"
      >
        {zoneName(gate, i18n.language)}
      </text>
    </g>
  );
}

/** Skipped while panning: redrawn only when a status or the level of detail changes. */
const SpotLayer = memo(function SpotLayer({
  spots,
  angle,
  detailed,
}: {
  spots: Spot[];
  angle: number;
  detailed: boolean;
}) {
  return (
    <g aria-hidden="true">
      {spots.map((spot) => (
        <g key={spot.id} transform={`translate(${spot.x} ${spot.y}) rotate(${angle})`}>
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
      ))}
    </g>
  );
});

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

/** Outlined, so it stands out from the spots in both themes. */
function Route({ path, scale }: { path: SpotRoute['path']; scale: number }) {
  const end = path[path.length - 1];
  const width = Math.min(1.6, 6 / scale);
  const line = {
    points: toPoints(path),
    fill: 'none',
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
  } as const;
  return (
    <g data-route pointerEvents="none">
      <polyline {...line} strokeWidth={width * 1.8} className="stroke-surface-raised" />
      <polyline {...line} strokeWidth={width} className="stroke-accent" />
      <circle
        cx={end.x}
        cy={end.y}
        r={Math.max(3, 14 / scale)}
        fill="none"
        strokeWidth={width * 0.7}
        className="stroke-accent"
      />
    </g>
  );
}

function SelectionFrame({
  zones,
  selectedId,
  scale,
}: {
  zones: MapZone[];
  selectedId: number | null;
  scale: number;
}) {
  const zone = zones.find((z) => z.spots.some((s) => s.id === selectedId));
  const spot = zone?.spots.find((s) => s.id === selectedId);
  if (!zone || !spot) return null;
  return (
    <rect
      transform={`translate(${spot.x} ${spot.y}) rotate(${zone.angle})`}
      x={-SPOT_LENGTH / 2}
      y={-SPOT_WIDTH / 2}
      width={SPOT_LENGTH}
      height={SPOT_WIDTH}
      rx={0.5}
      fill="none"
      strokeWidth={Math.min(0.5, 4 / scale)}
      className="stroke-fg"
    />
  );
}

function MapButton(props: {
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
      className="flex size-11 items-center justify-center rounded-lg border border-line bg-surface-raised shadow-sm hover:bg-surface disabled:text-fg-muted"
    >
      <Icon name={props.icon} />
    </button>
  );
}
