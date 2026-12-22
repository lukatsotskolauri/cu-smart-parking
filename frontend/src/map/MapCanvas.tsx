import { memo, useEffect, useEffectEvent, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import { zoneLoad, zoneName, type Spot } from '../api/parking';
import type { SpotRoute } from '../api/search';
import { Icon, type IconName } from '../components/Icon';
import {
  LABEL_HEIGHT,
  SPOT_LENGTH,
  SPOT_WIDTH,
  spotAt,
  surround,
  toPoints,
  withLabel,
  zoneAt,
  type MapZone,
  type Point,
} from './geometry';
import { StatusGlyph, TypeGlyph } from './glyphs';
import { STATUS_STYLE } from './status';
import { usePanZoom } from './usePanZoom';

interface Props {
  zones: MapZone[];
  selectedId: number | null;
  onSelect: (spot: Spot | null) => void;
  /** The way from an entrance to the recommended spot. */
  route: SpotRoute | null;
}

/** Space the details panel takes from the map (see SpotPanel), in pixels. */
const PANEL = { width: 340, height: 400 };
const WIDE_SCREEN = '(min-width: 768px)';

export function MapCanvas({ zones, selectedId, onSelect, route }: Props) {
  const { t } = useTranslation();
  // The layout never changes while the app runs, so a refresh of the statuses must not create
  // new bounds: that would redo the whole view.
  const {
    x: bx,
    y: by,
    width: bw,
    height: bh,
  } = surround(
    [
      ...zones.map((z) => withLabel(z.box)),
      // The entrances are outside of all zones.
      ...(route?.path.slice(0, 1) ?? []).map(({ x, y }) => ({ x, y, width: 0, height: 0 })),
    ],
    3,
  );
  const bounds = useMemo(() => ({ x: bx, y: by, width: bw, height: bh }), [bx, by, bw, bh]);

  const { setElement, endGesture, handlers, ...map } = usePanZoom(bounds);
  const { scale, x, y } = map.view;

  /** Move the map if the details panel is going to cover the spot. */
  const keepVisible = (spot: Spot) => {
    const wide = window.matchMedia(WIDE_SCREEN).matches;
    const overlapX = (spot.x + SPOT_WIDTH) * scale + x - (map.size.width - PANEL.width);
    const overlapY = (spot.y + SPOT_LENGTH) * scale + y - (map.size.height - PANEL.height);
    if (overlapY <= 0 || (wide && overlapX <= 0)) return;
    if (wide && overlapX < overlapY) map.moveBy(-overlapX, 0);
    else map.moveBy(0, -overlapY);
  };

  const zoomToZone = (zone: MapZone) => map.zoomTo(surround([withLabel(zone.box)], 2));

  /** A spot selected outside the map (the alternative of a taken one) may be off the screen. */
  const reveal = useEffectEvent(() => {
    const zone = zones.find((z) => z.spots.some((s) => s.id === selectedId));
    const spot = zone?.spots.find((s) => s.id === selectedId);
    if (!zone || !spot || map.isWhole) return;
    const [left, top] = [spot.x * scale + x, spot.y * scale + y];
    if (left < 0 || top < 0 || left > map.size.width || top > map.size.height) zoomToZone(zone);
  });
  useEffect(() => reveal(), [selectedId]);

  const showAll = useEffectEvent(map.showAll);
  const routeSpotId = route?.spot_id;
  useEffect(() => {
    if (routeSpotId !== undefined) showAll();
  }, [routeSpotId]);

  const onTap = (point: Point) => {
    const spot = map.isDetailed ? spotAt(zones, point) : undefined;
    onSelect(spot ?? null);
    if (spot) {
      keepVisible(spot);
      return;
    }
    const zone = zoneAt(zones, point);
    if (zone) zoomToZone(zone);
  };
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
            {zones.map((mapZone) => (
              <g key={mapZone.zone.id}>
                <rect
                  {...mapZone.box}
                  rx={1.5}
                  strokeWidth={0.3}
                  className="fill-map-zone stroke-line"
                />
                <SpotLayer spots={mapZone.spots} detailed={map.isDetailed} />
                {map.isDetailed && <CountdownLayer spots={mapZone.spots} />}
                <ZoneLabel mapZone={mapZone} scale={scale} onOpen={() => zoomToZone(mapZone)} />
              </g>
            ))}
            {route && <Route path={route.path} scale={scale} />}
            <SelectionFrame
              zones={zones}
              selectedId={selectedId ?? route?.spot_id ?? null}
              scale={scale}
            />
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

/** Code, name and load above a zone, and a focusable frame for keyboard users. */
function ZoneLabel({
  mapZone: { zone, box },
  scale,
  onOpen,
}: {
  mapZone: MapZone;
  scale: number;
  onOpen: () => void;
}) {
  const { t, i18n } = useTranslation();
  const load = zoneLoad(zone);
  const name = zoneName(zone, i18n.language);
  /** A size in meters that never looks bigger than `pixels` on the screen. */
  const atMost = (meters: number, pixels: number) => Math.min(meters, pixels / scale);
  const codeSize = atMost(8.5, 30);
  const textY = box.y - 3.2;
  const bar = { x: box.x, y: box.y - 2, height: 1.2, rx: 0.6 };

  return (
    <>
      <g aria-hidden="true">
        <text x={box.x} y={textY} fontSize={codeSize} className="fill-fg font-bold">
          {zone.code}
        </text>
        {/* The name needs a zone about 300 pixels wide. */}
        {scale >= 7 && (
          <text
            x={box.x + codeSize * 0.95}
            y={textY}
            fontSize={atMost(3.2, 14)}
            className="fill-fg-muted font-semibold"
          >
            {name}
          </text>
        )}
        <text
          x={box.x + box.width}
          y={textY}
          fontSize={atMost(7.5, 22)}
          textAnchor="end"
          className="fill-fg font-bold"
        >
          {t('common.percent', { value: load })}
        </text>
        <rect {...bar} width={box.width} className="fill-line" />
        <rect {...bar} width={(box.width * load) / 100} className="fill-fg-muted" />
      </g>
      {/* Keyboard access only; pointers are handled by the tap handler of the map. */}
      <rect
        x={box.x}
        y={box.y - LABEL_HEIGHT + 1}
        width={box.width}
        height={box.height + LABEL_HEIGHT - 1}
        rx={1.5}
        fill="transparent"
        strokeWidth={3 / scale}
        className="outline-none focus-visible:stroke-accent"
        role="button"
        tabIndex={0}
        aria-label={t('map.zoneLabel', { code: zone.code, name, load, free: zone.free })}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' && e.key !== ' ') return;
          e.preventDefault();
          onOpen();
        }}
      />
    </>
  );
}

/** Skipped while panning: redrawn only when a status or the level of detail changes. */
const SpotLayer = memo(function SpotLayer({
  spots,
  detailed,
}: {
  spots: Spot[];
  detailed: boolean;
}) {
  return (
    <g aria-hidden="true">
      {spots.map((spot) => (
        <g key={spot.id} transform={`translate(${spot.x} ${spot.y})`}>
          <rect
            x={-1.1}
            y={-2.3}
            width={2.2}
            height={4.6}
            rx={0.35}
            strokeWidth={0.2}
            className={STATUS_STYLE[spot.status].fill}
          />
          {spot.type === 'vip' && (
            // A frame around the status color, so VIP spots stand out at every zoom level.
            <rect
              data-vip
              x={-1.3}
              y={-2.5}
              width={2.6}
              height={5}
              rx={0.5}
              strokeWidth={0.35}
              className="fill-none stroke-vip"
            />
          )}
          {detailed && (
            <g className={STATUS_STYLE[spot.status].text}>
              <TypeGlyph type={spot.type} x={-0.6} y={-2.15} size={1.2} />
              {!spot.leaving_at && (
                <StatusGlyph status={spot.status} x={-0.7} y={-0.85} size={1.4} />
              )}
              <text y={1.85} fontSize={0.95} textAnchor="middle" className="fill-current font-bold">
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
  const [start, end] = [path[0], path[path.length - 1]];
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
        cx={start.x}
        cy={start.y}
        r={width * 1.6}
        strokeWidth={width * 0.6}
        className="fill-surface-raised stroke-accent"
      />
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
  const spot = zones.flatMap((z) => z.spots).find((s) => s.id === selectedId);
  if (!spot) return null;
  return (
    <rect
      x={spot.x - SPOT_WIDTH / 2}
      y={spot.y - SPOT_LENGTH / 2}
      width={SPOT_WIDTH}
      height={SPOT_LENGTH}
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
