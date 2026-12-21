import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ALGORITHMS,
  useComparison,
  useRoadGraph,
  type Algorithm,
  type RoadGraph,
  type Wish,
} from '../api/search';
import { useZones } from '../api/parking';
import { PageShell } from '../components/PageShell';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { WishFields } from '../components/WishFields';
import { SECONDARY_BUTTON } from '../components/buttons';
import { ComparisonTable } from '../search/ComparisonTable';
import { DEFAULT_SPEED, Player } from '../search/Player';

export function AlgorithmsPage() {
  const { t } = useTranslation();
  const { data: graph, error, refetch } = useRoadGraph();
  const content = () => {
    if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
    if (!graph) return <LoadingState />;
    if (graph.nodes.length === 0) return <EmptyState icon="algorithms" text={t('map.empty')} />;
    return <SearchLab graph={graph} />;
  };
  return (
    <PageShell title={t('nav.algorithms')}>
      <div>
        <h2 className="text-lg font-bold">{t('search.title')}</h2>
        <p className="max-w-2xl text-sm text-fg-muted">{t('search.intro')}</p>
      </div>
      {content()}
    </PageShell>
  );
}

const CARD = 'grid min-w-0 gap-4 rounded-xl border border-line bg-surface-raised p-4 sm:p-6';

function SearchLab({ graph }: { graph: RoadGraph }) {
  const { t } = useTranslation();
  const entrances = graph.nodes.filter((n) => n.type === 'entrance');
  const zones = useZones(true).data ?? [];
  const [wish, setWish] = useState<Wish>({ entrance: entrances[0].code, zone: null });
  const [algorithm, setAlgorithm] = useState<Algorithm>('astar');
  const [speed, setSpeed] = useState(DEFAULT_SPEED);
  const { data, error, isFetching, refetch, dataUpdatedAt } = useComparison(wish);
  const result = data?.results.find((r) => r.algorithm === algorithm);

  return (
    <>
      <section className={CARD}>
        <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
          <WishFields
            wish={wish}
            onChange={setWish}
            entrances={entrances}
            zoneCodes={zones.map((z) => z.code)}
          />
          <button
            type="button"
            disabled={isFetching}
            onClick={() => void refetch()}
            className={SECONDARY_BUTTON}
          >
            {t('search.again')}
          </button>
        </div>
        <div
          role="group"
          aria-label={t('search.algorithm')}
          className="grid grid-cols-2 gap-2 sm:grid-cols-4"
        >
          {ALGORITHMS.map((a) => (
            <button
              key={a}
              type="button"
              aria-pressed={a === algorithm}
              onClick={() => setAlgorithm(a)}
              className="min-h-11 rounded-lg border border-line px-2 text-sm font-semibold hover:border-accent aria-pressed:bg-accent aria-pressed:text-accent-fg"
            >
              {t(`search.algorithms.${a}`)}
            </button>
          ))}
        </div>
        <p className="text-sm">{t(`search.about.${algorithm}`)}</p>
        {error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : data && result ? (
          // Another algorithm or a new search starts from the first node.
          <Player
            key={`${algorithm}-${dataUpdatedAt}`}
            graph={graph}
            goals={data.goals}
            result={result}
            speed={speed}
            onSpeed={setSpeed}
          />
        ) : (
          <LoadingState />
        )}
      </section>
      {data && !error && (
        <section className={CARD}>
          <h2 className="text-lg font-bold">{t('search.comparison')}</h2>
          <ComparisonTable results={data.results} />
        </section>
      )}
    </>
  );
}
