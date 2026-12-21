import { memo, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { GraphNode, RoadGraph, SpotRoute } from '../api/search';
import { surround, toPoints } from '../map/geometry';

interface Props {
  graph: RoadGraph;
  goals: number[];
  result: SpotRoute;
  /** How many nodes have been expanded so far. */
  step: number;
}

/** The road network during a search. Shapes repeat what the colors say. */
export function GraphView({ graph, goals, result, step }: Props) {
  const { t } = useTranslation();
  const nodes = useMemo(() => new Map(graph.nodes.map((n) => [n.id, n])), [graph]);
  const box = useMemo(
    () =>
      surround(
        graph.nodes.map(({ x, y }) => ({ x, y, width: 0, height: 0 })),
        5,
      ),
    [graph],
  );
  const expanded = result.expansion_order.slice(0, step).map((id) => nodes.get(id)!);
  const current = expanded[expanded.length - 1];
  const start = expanded[0];
  const isDone = step === result.expansion_order.length;

  return (
    <svg
      role="img"
      aria-label={t('search.graph')}
      viewBox={`${box.x} ${box.y} ${box.width} ${box.height}`}
      className="w-full rounded-lg bg-surface"
    >
      <Network graph={graph} nodes={nodes} goals={goals} />
      <g className="fill-status-predicted">
        {expanded.map((n) => (
          <circle key={n.id} data-expanded cx={n.x} cy={n.y} r={1.15} />
        ))}
      </g>
      {isDone && (
        <polyline
          data-path
          points={toPoints(result.path)}
          fill="none"
          strokeWidth={1.6}
          strokeLinecap="round"
          strokeLinejoin="round"
          className="stroke-fg"
        />
      )}
      <circle cx={start.x} cy={start.y} r={2.6} className="fill-fg" />
      <circle
        cx={current.x}
        cy={current.y}
        r={2.2}
        strokeWidth={0.8}
        className="fill-status-booked stroke-status-booked-fg"
      />
    </svg>
  );
}

interface NetworkProps {
  graph: RoadGraph;
  nodes: Map<number, GraphNode>;
  goals: number[];
}

/** Does not change during the animation. */
const Network = memo(function Network({ graph, nodes, goals }: NetworkProps) {
  const roads = graph.edges
    .map(([a, b]) => [nodes.get(a)!, nodes.get(b)!])
    .map(([a, b]) => `M${a.x} ${a.y}L${b.x} ${b.y}`)
    .join('');
  const isGoal = new Set(goals);
  return (
    <>
      <path d={roads} fill="none" strokeWidth={0.5} className="stroke-map-road" />
      {graph.nodes.map(({ id, x, y }) =>
        isGoal.has(id) ? (
          <rect
            key={id}
            x={x - 1.1}
            y={y - 1.1}
            width={2.2}
            height={2.2}
            className="fill-status-free"
          />
        ) : (
          <circle key={id} cx={x} cy={y} r={0.6} className="fill-map-road" />
        ),
      )}
    </>
  );
});
