import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useClusters, type Clusters, type DriverPoint } from '../api/ml';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { useExplain } from '../lib/useExplain';
import { CARD, useWidth } from './chart';

/** Fixed order; past three a cluster keeps its shape and takes the muted ink. */
const COLORS = ['fill-series-1', 'fill-series-2', 'fill-series-3'];
const SHAPES = [
  'circle',
  'square',
  'triangle',
  'diamond',
  'circle',
  'square',
  'triangle',
  'diamond',
];
const colorOf = (cluster: number) => COLORS[cluster] ?? 'fill-fg-muted';

const HEIGHT = 260;
const MARGIN = { left: 40, right: 12, top: 12, bottom: 36 };

const clock = (hours: number) =>
  `${String(Math.floor(hours)).padStart(2, '0')}:${String(Math.round((hours % 1) * 60) % 60).padStart(2, '0')}`;

export function ClustersSection() {
  const { t } = useTranslation();
  const explain = useExplain();
  const { data, error, refetch } = useClusters();
  return (
    <section className={CARD} aria-labelledby="clusters-title">
      <div className="grid gap-1">
        <h2 id="clusters-title" className="text-section font-bold">
          {t('clusters.title')}
        </h2>
        <p className="max-w-2xl text-sm text-fg-muted">{t('clusters.intro')}</p>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !data ? (
        <LoadingState shape="chart" />
      ) : (
        <>
          {data.mine.status === 'ok' && <Mine data={data} />}
          <ul
            className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
            aria-label={t('clusters.legend')}
          >
            {data.clusters.map((c) => (
              <li key={c.index} className="grid gap-1 rounded-control bg-surface p-3 text-sm">
                <p className="flex items-center gap-2 font-semibold">
                  <Marker cluster={c.index} size={12} />
                  {explain(c.name)}
                  <span className="ml-auto font-normal text-fg-muted">
                    {t('clusters.drivers', { count: c.size })}
                  </span>
                </p>
                <p className="text-fg-muted">{explain(c.description)}</p>
              </li>
            ))}
          </ul>
          <Scatter data={data} />
          <KChoice data={data} />
        </>
      )}
    </section>
  );
}

function Mine({ data }: { data: Clusters }) {
  const { t } = useTranslation();
  const { mine } = data;
  return (
    <p className="rounded-control bg-surface p-3 text-sm">
      {mine.status === 'ok' && mine.explanation ? (
        <AiExplanation area="machine_learning" text={mine.explanation} />
      ) : (
        t(`clusters.mine.${mine.status}`)
      )}
    </p>
  );
}

function Marker({
  cluster,
  size,
  x = size / 2,
  y = size / 2,
}: {
  cluster: number;
  size: number;
  x?: number;
  y?: number;
}) {
  const r = size / 2;
  const shape = SHAPES[cluster % SHAPES.length];
  const common = { className: `${colorOf(cluster)} stroke-surface-raised`, strokeWidth: 1.5 };
  const mark =
    shape === 'circle' ? (
      <circle cx={x} cy={y} r={r} {...common} />
    ) : shape === 'square' ? (
      <rect x={x - r * 0.9} y={y - r * 0.9} width={r * 1.8} height={r * 1.8} rx={1} {...common} />
    ) : shape === 'triangle' ? (
      <path d={`M${x},${y - r}L${x + r},${y + r * 0.8}L${x - r},${y + r * 0.8}Z`} {...common} />
    ) : (
      <path d={`M${x},${y - r}L${x + r},${y}L${x},${y + r}L${x - r},${y}Z`} {...common} />
    );
  if (x !== size / 2 || y !== size / 2) return mark;
  return (
    <svg width={size} height={size} aria-hidden="true" className="shrink-0 overflow-visible">
      {mark}
    </svg>
  );
}

function Scatter({ data }: { data: Clusters }) {
  const { t } = useTranslation();
  const explain = useExplain();
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hovered, setHovered] = useState<DriverPoint | null>(null);
  const hours = data.points.map((p) => p.arrival_hour);
  const low = Math.floor(Math.min(...hours, 8));
  const high = Math.ceil(Math.max(...hours, 12));
  const days = Math.max(5, Math.ceil(Math.max(...data.points.map((p) => p.days_per_week))));
  const plotWidth = Math.max(width - MARGIN.left - MARGIN.right, 10);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (h: number) => MARGIN.left + ((h - low) / (high - low)) * plotWidth;
  const y = (d: number) => MARGIN.top + plotHeight * (1 - d / days);
  const me = data.points.find((p) => p.is_me);
  const hourTicks = Array.from({ length: high - low + 1 }, (_, i) => low + i).filter(
    (h, _, all) => all.length <= 8 || h % 2 === 0,
  );

  const pick = (event: React.PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const px = event.clientX - box.left;
    const py = event.clientY - box.top;
    let best: DriverPoint | null = null;
    let distance = 14; // a hit target larger than the mark
    for (const p of data.points) {
      const d = Math.hypot(x(p.arrival_hour) - px, y(p.days_per_week) - py);
      if (d < distance) [best, distance] = [p, d];
    }
    setHovered(best);
  };

  return (
    <figure className="grid gap-2">
      <figcaption className="text-sm font-semibold">{t('clusters.scatter')}</figcaption>
      <div ref={ref} className="relative">
        {width > 0 && (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label={t('clusters.scatterLabel', { count: data.points.length, k: data.k })}
            className="block touch-pan-y select-none"
            onPointerMove={pick}
            onPointerDown={pick}
            onPointerLeave={() => setHovered(null)}
          >
            {Array.from({ length: days + 1 }, (_, d) => (
              <g key={d}>
                <line
                  x1={MARGIN.left}
                  x2={width - MARGIN.right}
                  y1={y(d)}
                  y2={y(d)}
                  className="stroke-line"
                />
                <text
                  x={MARGIN.left - 6}
                  y={y(d)}
                  textAnchor="end"
                  dominantBaseline="middle"
                  className="fill-fg-muted text-[11px]"
                >
                  {d}
                </text>
              </g>
            ))}
            {hourTicks.map((h) => (
              <text
                key={h}
                x={x(h)}
                y={HEIGHT - 20}
                textAnchor={h === low ? 'start' : h === high ? 'end' : 'middle'}
                className="fill-fg-muted text-[11px] tabular-nums"
              >
                {clock(h)}
              </text>
            ))}
            <text
              x={MARGIN.left + plotWidth / 2}
              y={HEIGHT - 4}
              textAnchor="middle"
              className="fill-fg-muted text-[11px]"
            >
              {t('clusters.xAxis')}
            </text>
            <text
              transform={`translate(10 ${MARGIN.top + plotHeight / 2}) rotate(-90)`}
              textAnchor="middle"
              className="fill-fg-muted text-[11px]"
            >
              {t('clusters.yAxis')}
            </text>
            {data.points.map((p, i) => (
              <Marker
                key={i}
                cluster={p.cluster}
                size={8}
                x={x(p.arrival_hour)}
                y={y(p.days_per_week)}
              />
            ))}
            {me && (
              <g pointerEvents="none">
                <circle
                  cx={x(me.arrival_hour)}
                  cy={y(me.days_per_week)}
                  r={9}
                  fill="none"
                  strokeWidth={2}
                  className="stroke-fg"
                />
                <text
                  x={x(me.arrival_hour) + 12}
                  y={y(me.days_per_week) - 8}
                  className="fill-fg text-xs font-bold"
                >
                  {t('clusters.you')}
                </text>
              </g>
            )}
            {hovered && (
              <circle
                cx={x(hovered.arrival_hour)}
                cy={y(hovered.days_per_week)}
                r={7}
                fill="none"
                strokeWidth={2}
                pointerEvents="none"
                className="stroke-fg"
              />
            )}
          </svg>
        )}
        {hovered && (
          <div
            role="status"
            className="pointer-events-none floating absolute z-10 rounded-control px-2 py-1 text-xs"
            style={{
              top: Math.max(y(hovered.days_per_week) - 60, 0),
              ...(x(hovered.arrival_hour) > width / 2
                ? { right: width - x(hovered.arrival_hour) + 10 }
                : { left: x(hovered.arrival_hour) + 10 }),
            }}
          >
            <p className="font-semibold">{explain(data.clusters[hovered.cluster].name)}</p>
            <p className="tabular-nums">
              {t('clusters.point', {
                time: clock(hovered.arrival_hour),
                days: hovered.days_per_week.toFixed(1),
              })}
            </p>
          </div>
        )}
      </div>
    </figure>
  );
}

/** Why this k: the silhouette score chose it; the inertia is the elbow curve. */
function KChoice({ data }: { data: Clusters }) {
  const { t } = useTranslation();
  return (
    <details className="text-sm">
      <summary className="min-h-11 cursor-pointer content-center font-semibold">
        {t('clusters.whyK', { k: data.k })}
      </summary>
      <p className="mb-2 max-w-2xl text-fg-muted">{t('clusters.kHint')}</p>
      <div className="overflow-x-auto">
        <table className="text-right tabular-nums">
          <thead className="text-fg-muted">
            <tr>
              <th scope="col" className="py-1.5 pr-4 text-left font-semibold">
                k
              </th>
              <th scope="col" className="px-4 py-1.5 font-semibold">
                {t('clusters.inertia')}
              </th>
              <th scope="col" className="py-1.5 pl-4 font-semibold">
                {t('clusters.silhouette')}
              </th>
            </tr>
          </thead>
          <tbody>
            {data.choices.map((c) => (
              <tr key={c.k} className={`border-t border-line ${c.k === data.k ? 'font-bold' : ''}`}>
                <th scope="row" className="py-1.5 pr-4 text-left">
                  {c.k}
                </th>
                <td className="px-4 py-1.5">{c.inertia.toFixed(0)}</td>
                <td className="py-1.5 pl-4">{c.silhouette.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
