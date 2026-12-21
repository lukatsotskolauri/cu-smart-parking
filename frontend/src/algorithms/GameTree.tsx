import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { TreeNode } from '../api/ai';

/** Pixels: distance between leaves, between levels, and half a node. */
const COLUMN = 34;
const ROW = 84;
const SIZE = 13;

interface Placed {
  node: TreeNode;
  x: number;
  y: number;
  parent: Placed | null;
  /** On the line that is played if both sides always choose their best move. */
  isBest: boolean;
}

/** Leaves stand side by side and every parent is centered above its children. */
function layOut(tree: TreeNode) {
  const placed: Placed[] = [];
  let leaves = 0;
  let depth = 0;
  const place = (node: TreeNode, level: number, parent: Placed | null, isBest: boolean): Placed => {
    const self: Placed = { node, x: 0, y: SIZE + 8 + level * ROW, parent, isBest };
    placed.push(self);
    depth = Math.max(depth, level);
    if (node.children.length === 0) {
      self.x = (leaves++ + 0.5) * COLUMN;
      return self;
    }
    // The first of several equal moves is played, as on the server.
    const best = node.children.findIndex((child) => child.value === node.value);
    const children = node.children.map((child, index) =>
      place(child, level + 1, self, isBest && index === best),
    );
    self.x = (children[0].x + children[children.length - 1].x) / 2;
    return self;
  };
  place(tree, 0, null, true);
  return { placed, width: leaves * COLUMN, height: depth * ROW + 2 * SIZE + 28 };
}

const LEGEND = {
  max: <path d="M8 2 15 14H1Z" className="fill-status-predicted" />,
  min: <path d="M8 14 1 2h14Z" className="fill-status-booked" />,
  best: <path d="M0 8h16" strokeWidth={4} className="stroke-fg" />,
  pruned: <path d="M0 8h16" strokeWidth={2} strokeDasharray="4 3" className="stroke-map-road" />,
};

/** MAX nodes point up, MIN nodes down. Branches that Alpha-Beta skipped are grey and dashed. */
export function GameTree({ tree }: { tree: TreeNode }) {
  const { t } = useTranslation();
  const { placed, width, height } = useMemo(() => layOut(tree), [tree]);
  // The best line is drawn last, so that nothing covers it.
  const edges = placed.filter((p) => p.parent).sort((a, b) => Number(a.isBest) - Number(b.isBest));

  return (
    <div className="grid min-w-0 gap-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-muted">
        {Object.entries(LEGEND).map(([key, symbol]) => (
          <li key={key} className="flex items-center gap-1.5">
            <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4">
              {symbol}
            </svg>
            {t(`minimax.legend.${key}`)}
          </li>
        ))}
      </ul>
      <div className="overflow-x-auto rounded-lg bg-surface py-2" tabIndex={0}>
        <svg
          role="img"
          aria-label={t('minimax.treeLabel')}
          width={width}
          height={height}
          className="mx-auto block"
        >
          {edges.map(({ node, x, y, parent, isBest }, index) => (
            <line
              key={index}
              x1={parent!.x}
              y1={parent!.y}
              x2={x}
              y2={y}
              strokeWidth={isBest ? 4 : 1.25}
              strokeDasharray={node.pruned ? '4 3' : undefined}
              className={isBest ? 'stroke-fg' : 'stroke-map-road'}
            />
          ))}
          {placed.map((p, index) => (
            <Node key={index} {...p} />
          ))}
        </svg>
      </div>
    </div>
  );
}

const KINDS = {
  max: {
    shape: `M0 ${-SIZE - 5} ${SIZE + 6} ${SIZE - 2}H${-SIZE - 6}Z`,
    textY: 7,
    fill: 'fill-status-predicted',
    text: 'fill-status-predicted-fg',
  },
  min: {
    shape: `M0 ${SIZE + 5} ${-SIZE - 6} ${-SIZE + 2}H${SIZE + 6}Z`,
    textY: 0,
    fill: 'fill-status-booked',
    text: 'fill-status-booked-fg',
  },
  leaf: {
    shape: `M${-SIZE} ${-SIZE + 3}H${SIZE}V${SIZE - 3}H${-SIZE}Z`,
    textY: 3.5,
    fill: 'fill-surface-raised stroke-map-road',
    text: 'fill-fg',
  },
};

function Node({ node, x, y }: Placed) {
  const isLeaf = node.children.length === 0;
  const kind = KINDS[isLeaf ? 'leaf' : node.is_max ? 'max' : 'min'];
  return (
    <g data-pruned={node.pruned || undefined} transform={`translate(${x} ${y})`}>
      <path d={kind.shape} className={node.pruned ? 'fill-map-zone' : kind.fill} />
      <text
        y={kind.textY}
        textAnchor="middle"
        className={`text-[9px] font-semibold tabular-nums ${node.pruned ? 'fill-fg-muted' : kind.text}`}
      >
        {node.value.toFixed(2).replace(/^0/, '')}
      </text>
      <text
        x={isLeaf ? 0 : SIZE + 8}
        y={isLeaf ? SIZE + 9 : 4}
        textAnchor={isLeaf ? 'middle' : 'start'}
        // The outline keeps the letter readable where a line crosses it.
        paintOrder="stroke"
        strokeWidth={4}
        className={`stroke-surface text-xs font-bold ${node.pruned ? 'fill-fg-muted' : 'fill-fg'}`}
      >
        {node.move}
      </text>
    </g>
  );
}
