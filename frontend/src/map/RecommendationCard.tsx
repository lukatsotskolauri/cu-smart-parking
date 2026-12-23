import type { UseQueryResult } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import type { GraphNode, SpotRoute, Wish } from '../api/search';
import { Icon } from '../components/Icon';
import { ErrorState, LoadingState } from '../components/States';
import { WishFields } from '../components/WishFields';
import { AiExplanation } from '../components/badges';
import { PRIMARY_BUTTON } from '../components/buttons';
import { SpotChance } from './SpotChance';
import type { MapZone } from './geometry';

interface Props {
  wish: Wish;
  onWish: (wish: Wish) => void;
  entrances: GraphNode[];
  zones: MapZone[];
  search: UseQueryResult<SpotRoute>;
  /** Show the details of the spot, where it can be booked. */
  onOpen: (spotId: number) => void;
  onClose: () => void;
}

/** The recommended spot and why; beside the map, so that it never covers the route. */
export function RecommendationCard({
  wish,
  onWish,
  entrances,
  zones,
  search,
  onOpen,
  onClose,
}: Props) {
  const { t } = useTranslation();
  const { data, error, isFetching } = search;
  const spot = data && zones.flatMap((z) => z.spots).find((s) => s.id === data.spot_id);
  const isGone = spot !== undefined && spot.status !== 'free';
  const searchAgain = () => void search.refetch();

  const outcome = () => {
    if (isFetching) return <LoadingState />;
    if (error) return <ErrorState error={error} onRetry={searchAgain} />;
    if (!data) return null;
    return (
      <>
        <p role="status" className="text-sm">
          <AiExplanation area="search" text={data.explanation} />
        </p>
        {spot && !isGone && <SpotChance spot={spot} />}
        {isGone && (
          <p role="alert" className="text-sm font-semibold text-danger">
            {t('search.gone')}
          </p>
        )}
        <button
          type="button"
          onClick={isGone ? searchAgain : () => onOpen(data.spot_id)}
          className={PRIMARY_BUTTON}
        >
          {isGone ? t('search.again') : t('search.open', { spot: data.spot_code })}
        </button>
      </>
    );
  };

  return (
    <aside
      aria-labelledby="recommendation-title"
      className="grid max-h-3/5 shrink-0 content-start gap-3 overflow-y-auto border-t border-line bg-surface-raised p-4 md:max-h-full md:w-80 md:border-t-0 md:border-l"
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="recommendation-title" className="text-lg font-bold">
          {t('search.recommended')}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t('common.close')}
          className="-m-1 flex size-11 items-center justify-center rounded-lg hover:bg-surface"
        >
          <Icon name="close" />
        </button>
      </div>
      <WishFields
        wish={wish}
        onChange={onWish}
        entrances={entrances}
        zoneCodes={zones.map((z) => z.zone.code)}
      />
      {outcome()}
    </aside>
  );
}
