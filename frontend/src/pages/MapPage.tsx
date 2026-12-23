import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Booking } from '../api/bookings';
import { useIsMockData } from '../api/health';
import { useParseBooking } from '../api/nlp';
import { useLiveStatuses } from '../api/live';
import { useAllSpots, useCampus, useZones } from '../api/parking';
import { useBestSpot, useRoadGraph, type Wish } from '../api/search';
import { Icon } from '../components/Icon';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON } from '../components/buttons';
import { Segmented } from '../components/Segmented';
import { prefersReducedMotion } from '../lib/motion';
import { useFullscreen } from '../lib/useFullscreen';
import { AssistantCard } from '../map/AssistantCard';
import { Legend } from '../map/Legend';
import type { BookingDraft } from '../map/BookingForm';
import { MapCanvas } from '../map/MapCanvas';
import { NlpCard, NlpInput } from '../map/NlpCard';
import { RecommendationCard } from '../map/RecommendationCard';
import { SpotList } from '../map/SpotList';
import { SpotPanel } from '../map/SpotPanel';
import { buildMapLots, buildMapZones } from '../map/geometry';
import { buildProjection, projectCampus, projectLots, projectRoute } from '../map/projection';

const VIEWS = [
  { key: 'map', label: 'map.mapView' },
  { key: 'list', label: 'map.listView' },
] as const;

export function MapPage() {
  const { t } = useTranslation();
  const live = useLiveStatuses();
  const isMockData = useIsMockData();
  const zones = useZones(live !== null);
  const campus = useCampus();
  const {
    zoneSpots,
    error: spotsError,
    refetch: refetchSpots,
  } = useAllSpots(zones.data, live !== null);
  const [view, setView] = useState<'map' | 'list'>('map');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [confirmed, setConfirmed] = useState<Booking | null>(null);
  /** The typed request; its card shows while it is open. */
  const parse = useParseBooking();
  const [isChatOpen, setChatOpen] = useState(false);
  const [draft, setDraft] = useState<BookingDraft | null>(null);
  const ask = (text: string) => {
    setWish(null);
    setSelectedId(null);
    setView('map');
    setChatOpen(true);
    parse.mutate(text);
  };

  /** What to search for; null = no recommendation on the map. */
  const [wish, setWish] = useState<Wish | null>(null);
  const entrances = useRoadGraph().data?.nodes.filter((n) => n.type === 'entrance');
  const best = useBestSpot(wish);
  const canSearch = !!entrances?.length && !best.isFetching;
  const findBest = () => {
    setView('map');
    setSelectedId(null);
    setChatOpen(false);
    if (wish) void best.refetch();
    else if (entrances) setWish({ entrance: entrances[0].code, zone: null });
  };
  const route = (wish && !best.error && best.data) || null;

  const mapZones = useMemo(
    () => buildMapZones(zones.data ?? [], zoneSpots, live),
    [zones.data, zoneSpots, live],
  );
  const mapLots = useMemo(
    () => buildMapLots(campus.data?.lots ?? [], mapZones),
    [campus.data, mapZones],
  );
  // The map draws the campus on its picture; lists and counts do not need positions.
  const projection = useMemo(
    () => (campus.data ? buildProjection(campus.data) : null),
    [campus.data],
  );
  const pictureLots = useMemo(
    () => (projection ? projectLots(mapLots, projection) : mapLots),
    [mapLots, projection],
  );
  const pictureRoute = useMemo(
    () => (route && projection ? projectRoute(route, mapLots, projection, pictureLots) : route),
    [route, mapLots, projection, pictureLots],
  );
  const pictureCampus = useMemo(
    () => (campus.data && projection ? projectCampus(campus.data, projection) : campus.data),
    [campus.data, projection],
  );
  // Wait for all zones, so the map does not jump while they arrive.
  const isComplete =
    zones.data !== undefined && campus.data !== undefined && zoneSpots.length === zones.data.length;
  const error = zones.error ?? campus.error ?? spotsError;
  const selectedZone = mapZones.find((z) => z.spots.some((s) => s.id === selectedId));
  const selectedSpot = selectedZone?.spots.find((s) => s.id === selectedId);
  const { isFull, enter, exit } = useFullscreen();
  const hasPanel = !selectedSpot && (isChatOpen || (wish !== null && view === 'map'));
  const mapArea = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (
      selectedId === null ||
      view !== 'map' ||
      isFull ||
      window.matchMedia('(min-width: 768px)').matches
    )
      return;
    mapArea.current?.scrollIntoView({
      block: 'start',
      behavior: prefersReducedMotion() ? 'auto' : 'smooth',
    });
  }, [selectedId, view, isFull]);
  const sum = (key: 'free' | 'total') => mapZones.reduce((n, z) => n + z.zone[key], 0);
  const retry = () => {
    void zones.refetch();
    void campus.refetch();
    refetchSpots();
  };

  return (
    // On phones the page scrolls, so the map keeps a usable height below the cards.
    <div className="flex min-h-full flex-col md:h-full">
      <div
        inert={isFull}
        className="stagger grid gap-2.5 border-b border-line bg-surface-raised p-3 sm:px-4 lg:grid-cols-2 lg:grid-rows-[auto_auto_1fr] lg:items-start lg:gap-x-4"
      >
        <div className="flex items-center justify-between gap-3 lg:col-span-2">
          <div className="min-w-0">
            <h1 className="text-xl leading-tight font-bold tracking-tight">{t('map.title')}</h1>
            {isComplete && (
              <p className="flex flex-wrap gap-x-3 text-sm text-fg-muted">
                <span>{t('map.summary', { free: sum('free'), total: sum('total') })}</span>
                <span role="status" className="flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className={`size-2 rounded-full ${live ? 'animate-pulse bg-status-free' : 'border border-fg-muted'}`}
                  />
                  {t(live ? 'map.live' : 'map.reconnecting')}
                </span>
                {isMockData && (
                  <span title={t('simulated.data')}>
                    <SimulatedBadge />
                  </span>
                )}
              </p>
            )}
          </div>
          <Segmented
            label={t('map.view')}
            value={view}
            onChange={setView}
            options={VIEWS.map(({ key, label }) => ({
              value: key,
              content: (
                <span className="flex items-center gap-1.5 px-2.5">
                  <Icon name={key} className="size-4" />
                  {t(label)}
                </span>
              ),
            }))}
          />
        </div>
        {isComplete && mapZones.length > 0 && (
          // On phones the map needs the space while a search or a request is open.
          <div className={`lg:row-span-2 ${isChatOpen || wish ? 'max-md:hidden' : ''}`}>
            <AssistantCard />
          </div>
        )}
        {isComplete && mapZones.length > 0 && (
          <button
            type="button"
            disabled={!canSearch}
            onClick={findBest}
            className={`${PRIMARY_BUTTON} sm:max-lg:justify-self-start ${wish ? 'max-md:hidden' : ''}`}
          >
            <Icon name="route" />
            {t('search.findBest')}
          </button>
        )}
        {isComplete && mapZones.length > 0 && (
          <div className={isChatOpen || wish ? 'max-md:hidden' : ''}>
            <NlpInput onAsk={ask} isBusy={parse.isPending} />
          </div>
        )}
        {view === 'map' && (
          // From tablets on it floats over the map; on phones a search needs this space.
          <div className={`md:hidden ${wish || isChatOpen ? 'hidden' : ''}`}>
            <Legend />
          </div>
        )}
        {error && <ErrorState error={error} onRetry={retry} />}
      </div>

      <div
        ref={mapArea}
        // On phones the map fills the screen while the sheet covers its lower part.
        role={isFull ? 'dialog' : undefined}
        aria-label={isFull ? t('map.title') : undefined}
        className={`flex flex-col ${
          isFull
            ? 'fixed inset-0 z-40 animate-fade bg-surface'
            : 'relative min-h-0 flex-1 max-md:shrink-0'
        } ${
          isFull
            ? ''
            : selectedSpot && view === 'map'
              ? 'max-md:min-h-[calc(100dvh-7rem-env(safe-area-inset-bottom))]'
              : 'max-md:min-h-[30rem]'
        }`}
      >
        {!isComplete ? (
          !error && <LoadingState shape={view === 'map' ? 'map' : 'list'} />
        ) : mapLots.length === 0 || !campus.data ? (
          <div className="p-4">
            <EmptyState art="map" text={t('map.empty')} />
          </div>
        ) : view === 'map' ? (
          <MapCanvas
            campus={pictureCampus ?? campus.data}
            lots={pictureLots}
            selectedId={selectedId}
            onSelect={(spot) => {
              setDraft(null);
              setSelectedId(spot?.id ?? null);
            }}
            route={pictureRoute}
            hasPanel={hasPanel}
            isFull={isFull}
            onFull={(full) => (full ? enter() : exit())}
            onFindBest={canSearch ? findBest : undefined}
          />
        ) : (
          <div className="flex-1 md:min-h-0 md:overflow-y-auto">
            <SpotList
              hasPanel={hasPanel || selectedSpot !== undefined}
              lots={mapLots}
              selectedId={selectedId}
              onSelect={(spot) => {
                setDraft(null);
                setSelectedId(spot.id);
              }}
            />
          </div>
        )}
        {isChatOpen && !selectedSpot && (
          <NlpCard
            isFull={isFull}
            parse={parse}
            onAsk={ask}
            onOpen={(spotId, period) => {
              setDraft(period);
              setSelectedId(spotId);
            }}
            onBooked={(booking) => {
              setConfirmed(booking);
              setSelectedId(booking.spot_id);
            }}
            onClose={() => {
              setChatOpen(false);
              parse.reset();
            }}
          />
        )}
        {wish && !selectedSpot && view === 'map' && (
          <RecommendationCard
            isFull={isFull}
            wish={wish}
            onWish={setWish}
            entrances={entrances ?? []}
            zones={mapZones}
            search={best}
            onOpen={setSelectedId}
            onClose={() => setWish(null)}
          />
        )}
        {selectedZone && selectedSpot && (
          <SpotPanel
            key={selectedSpot.id}
            spot={selectedSpot}
            zone={selectedZone.zone}
            lot={mapLots.find((l) => l.lot.id === selectedZone.zone.lot_id)?.lot ?? null}
            confirmed={confirmed?.spot_id === selectedSpot.id ? confirmed : null}
            draft={draft}
            onBooked={(booking) => {
              // Also when it is the alternative spot that was booked.
              setConfirmed(booking);
              setSelectedId(booking.spot_id);
            }}
            onClose={() => {
              setSelectedId(null);
              setDraft(null);
              // The booked spot is not free any more, so its recommendation is done.
              if (confirmed) {
                setWish(null);
                setChatOpen(false);
              }
              setConfirmed(null);
            }}
          />
        )}
      </div>
    </div>
  );
}
