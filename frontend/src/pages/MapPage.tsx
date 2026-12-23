import { useMemo, useState } from 'react';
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
import { AssistantCard } from '../map/AssistantCard';
import { Legend } from '../map/Legend';
import type { BookingDraft } from '../map/BookingForm';
import { MapCanvas } from '../map/MapCanvas';
import { NlpCard, NlpInput } from '../map/NlpCard';
import { RecommendationCard } from '../map/RecommendationCard';
import { SpotPanel } from '../map/SpotPanel';
import { ZoneList } from '../map/ZoneList';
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
  const sum = (key: 'free' | 'total') => mapZones.reduce((n, z) => n + z.zone[key], 0);
  const retry = () => {
    void zones.refetch();
    void campus.refetch();
    refetchSpots();
  };

  return (
    // On phones the page scrolls, so the map keeps a usable height below the cards.
    <div className="flex h-full flex-col max-md:overflow-y-auto">
      <div className="grid gap-2 border-b border-line bg-surface-raised p-3 sm:px-4">
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-lg leading-tight font-bold">{t('map.title')}</h1>
            {isComplete && (
              <p className="flex flex-wrap gap-x-3 text-sm text-fg-muted">
                <span>{t('map.summary', { free: sum('free'), total: sum('total') })}</span>
                <span role="status" className="flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className={`size-2 rounded-full ${live ? 'bg-status-free' : 'border border-fg-muted'}`}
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
          <div
            role="group"
            aria-label={t('map.view')}
            className="flex shrink-0 rounded-lg border border-line p-0.5"
          >
            {VIEWS.map(({ key, label }) => (
              <button
                key={key}
                type="button"
                aria-pressed={view === key}
                onClick={() => setView(key)}
                className={`flex h-11 items-center gap-1.5 rounded-md px-2.5 text-sm font-semibold ${
                  view === key ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
                }`}
              >
                <Icon name={key} className="size-4" />
                {t(label)}
              </button>
            ))}
          </div>
        </div>
        {isComplete && mapZones.length > 0 && (
          // On phones the map needs the space while a search or a request is open.
          <div className={isChatOpen || wish ? 'max-md:hidden' : ''}>
            <AssistantCard />
          </div>
        )}
        {isComplete && mapZones.length > 0 && (
          <button
            type="button"
            disabled={!entrances?.length || best.isFetching}
            onClick={() => {
              setView('map');
              setSelectedId(null);
              setChatOpen(false);
              if (wish) void best.refetch();
              else if (entrances) setWish({ entrance: entrances[0].code, zone: null });
            }}
            className={`${PRIMARY_BUTTON} sm:justify-self-start ${wish ? 'max-md:hidden' : ''}`}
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
          // On phones the recommendation needs this space.
          <div
            className={`${wish || isChatOpen ? 'hidden md:flex' : 'flex'} flex-wrap items-center justify-between gap-x-4 gap-y-1.5`}
          >
            <Legend />
            <p className="hidden text-xs text-fg-muted md:block">
              {t('map.hint')} <span className="hidden xl:inline">{t('map.loadHint')}</span>
            </p>
          </div>
        )}
        {error && <ErrorState error={error} onRetry={retry} />}
      </div>

      <div className="relative flex min-h-0 flex-1 flex-col max-md:min-h-[26rem] max-md:shrink-0 md:flex-row">
        {!isComplete ? (
          !error && <LoadingState />
        ) : mapLots.length === 0 || !campus.data ? (
          <div className="p-4">
            <EmptyState icon="map" text={t('map.empty')} />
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
          />
        ) : (
          <div className="h-full overflow-y-auto">
            <ZoneList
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
