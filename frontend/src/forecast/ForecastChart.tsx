import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { ZoneForecast } from '../api/ml';
import { formatTime } from '../lib/time';
import { useWidth } from './chart';

const HEIGHT = 160;
const MARGIN = { left: 40, right: 10, top: 10, bottom: 24 };

/** One section: the forecast and, for past hours, what really happened. Every section has the
 * same scale, so that they can be compared. */
export function ForecastChart({
  zone,
  name,
  origin,
  yTicks,
  format,
}: {
  zone: ZoneForecast;
  name: string;
  origin: string;
  /** From 0 to the top of the scale. */
  yTicks: number[];
  format: (value: number) => string;
}) {
  const { t } = useTranslation();
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hovered, setHovered] = useState<number | null>(null);
  const points = zone.points;
  const top = yTicks[yTicks.length - 1] || 1;
  const plotWidth = Math.max(width - MARGIN.left - MARGIN.right, 10);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (i: number) => MARGIN.left + (plotWidth * i) / Math.max(points.length - 1, 1);
  const y = (value: number) => MARGIN.top + plotHeight * (1 - Math.min(value, top) / top);
  const value = (v: number | string | null) => (v === null ? null : Number(v));

  const path = (key: 'actual' | 'predicted') =>
    points
      .map((p, i) => ({ i, v: value(p[key]) }))
      .filter((p): p is { i: number; v: number } => p.v !== null)
      .map((p, n) => `${n ? 'L' : 'M'}${x(p.i).toFixed(1)},${y(p.v).toFixed(1)}`)
      .join('');
  const now = points.findIndex((p) => p.at === origin);
  const pick = (clientX: number, box: DOMRect) => {
    const i = Math.round(((clientX - box.left - MARGIN.left) / plotWidth) * (points.length - 1));
    setHovered(Math.min(Math.max(i, 0), points.length - 1));
  };
  const shown = hovered === null ? null : points[hovered];
  const peak = Math.max(...points.map((p) => value(p.predicted) ?? 0));

  return (
    <figure className="grid gap-1">
      <figcaption className="text-sm font-semibold">{name}</figcaption>
      <div ref={ref} className="relative">
        {width > 0 && (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label={t('forecast.chartLabel', { name, peak: format(peak) })}
            className="block touch-pan-y select-none"
            onPointerMove={(e) => pick(e.clientX, e.currentTarget.getBoundingClientRect())}
            onPointerDown={(e) => pick(e.clientX, e.currentTarget.getBoundingClientRect())}
            onPointerLeave={() => setHovered(null)}
          >
            {yTicks.map((tick) => (
              <g key={tick}>
                <line
                  x1={MARGIN.left}
                  x2={width - MARGIN.right}
                  y1={y(tick)}
                  y2={y(tick)}
                  className="stroke-line"
                />
                <text
                  x={MARGIN.left - 6}
                  y={y(tick)}
                  textAnchor="end"
                  dominantBaseline="middle"
                  className="fill-fg-muted text-[11px] tabular-nums"
                >
                  {format(tick)}
                </text>
              </g>
            ))}
            {points.map((p, i) =>
              i % 6 === 0 ? (
                <text
                  key={p.at}
                  x={x(i)}
                  y={HEIGHT - 6}
                  textAnchor="middle"
                  className="fill-fg-muted text-[11px] tabular-nums"
                >
                  {formatTime(new Date(p.at))}
                </text>
              ) : null,
            )}
            {now >= 0 && (
              <g>
                <line
                  x1={x(now)}
                  x2={x(now)}
                  y1={MARGIN.top}
                  y2={MARGIN.top + plotHeight}
                  className="stroke-fg-muted"
                  strokeDasharray="3 3"
                />
                {/* Left of the line: the forecast climbs right after it. */}
                <text
                  x={x(now) - 4}
                  y={MARGIN.top + 10}
                  textAnchor="end"
                  className="fill-fg-muted text-[11px] font-semibold"
                >
                  {t('forecast.now')}
                </text>
              </g>
            )}
            <path
              d={path('predicted')}
              fill="none"
              strokeWidth={2}
              strokeLinejoin="round"
              className="stroke-series-1"
            />
            <path
              d={path('actual')}
              fill="none"
              strokeWidth={2}
              strokeLinejoin="round"
              className="stroke-fg"
            />
            {points.map((p, i) =>
              p.actual === null ? null : (
                <circle
                  key={p.at}
                  cx={x(i)}
                  cy={y(Number(p.actual))}
                  r={hovered === i ? 5 : 3}
                  className="fill-fg stroke-surface-raised"
                  strokeWidth={2}
                />
              ),
            )}
            {shown && hovered !== null && (
              <g pointerEvents="none">
                <line
                  x1={x(hovered)}
                  x2={x(hovered)}
                  y1={MARGIN.top}
                  y2={MARGIN.top + plotHeight}
                  className="stroke-fg"
                  strokeOpacity={0.4}
                />
                {shown.predicted !== null && (
                  <circle
                    cx={x(hovered)}
                    cy={y(Number(shown.predicted))}
                    r={5}
                    className="fill-series-1 stroke-surface-raised"
                    strokeWidth={2}
                  />
                )}
              </g>
            )}
          </svg>
        )}
        {shown && hovered !== null && (
          <div
            role="status"
            className="pointer-events-none absolute top-0 z-10 rounded-lg border border-line bg-surface-raised px-2 py-1 text-xs shadow-lg"
            style={
              x(hovered) > width / 2 ? { right: width - x(hovered) + 8 } : { left: x(hovered) + 8 }
            }
          >
            <p className="font-semibold tabular-nums">{formatTime(new Date(shown.at))}</p>
            {shown.actual !== null && (
              <p className="tabular-nums">
                {t('forecast.actual')}: {format(Number(shown.actual))}
              </p>
            )}
            {shown.predicted !== null && (
              <p className="tabular-nums">
                {t('forecast.predicted')}: {format(Number(shown.predicted))}
              </p>
            )}
          </div>
        )}
      </div>
    </figure>
  );
}
