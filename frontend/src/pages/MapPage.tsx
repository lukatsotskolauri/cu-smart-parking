import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Booking } from '../api/bookings';
import { useLiveStatuses } from '../api/live';
import { useAllSpots, useZones } from '../api/parking';
import { Icon } from '../components/Icon';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { Legend } from '../map/Legend';
import { MapCanvas } from '../map/MapCanvas';
import { SpotPanel } from '../map/SpotPanel';
import { ZoneList } from '../map/ZoneList';
import { buildMapZones } from '../map/geometry';

const VIEWS = [
  { key: 'map', label: 'map.mapView' },
  { key: 'list', label: 'map.listView' },
] as const;

export function MapPage() {
  const { t } = useTranslation();
  const live = useLiveStatuses();
  const zones = useZones(live !== null);
  const {
    zoneSpots,
    error: spotsError,
    refetch: refetchSpots,
  } = useAllSpots(zones.data, live !== null);
  const [view, setView] = useState<'map' | 'list'>('map');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [confirmed, setConfirmed] = useState<Booking | null>(null);

  const mapZones = useMemo(
    () => buildMapZones(zones.data ?? [], zoneSpots, live),
    [zones.data, zoneSpots, live],
  );
  // Wait for all zones, so the map does not jump while they arrive.
  const isComplete = zones.data !== undefined && zoneSpots.length === zones.data.length;
  const error = zones.error ?? spotsError;
  const selectedZone = mapZones.find((z) => z.spots.some((s) => s.id === selectedId));
  const selectedSpot = selectedZone?.spots.find((s) => s.id === selectedId);
  const sum = (key: 'free' | 'total') => mapZones.reduce((n, z) => n + z.zone[key], 0);
  const retry = () => {
    void zones.refetch();
    refetchSpots();
  };

  return (
    <div className="flex h-full flex-col">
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
                className={`flex h-9 items-center gap-1.5 rounded-md px-2.5 text-sm font-semibold ${
                  view === key ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
                }`}
              >
                <Icon name={key} className="size-4" />
                {t(label)}
              </button>
            ))}
          </div>
        </div>
        {view === 'map' && (
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5">
            <Legend />
            <p className="hidden text-xs text-fg-muted md:block">
              {t('map.hint')} <span className="hidden xl:inline">{t('map.loadHint')}</span>
            </p>
          </div>
        )}
        {error && <ErrorState error={error} onRetry={retry} />}
      </div>

      <div className="relative min-h-0 flex-1">
        {!isComplete ? (
          !error && <LoadingState />
        ) : mapZones.length === 0 ? (
          <div className="p-4">
            <EmptyState icon="map" text={t('map.empty')} />
          </div>
        ) : view === 'map' ? (
          <MapCanvas
            zones={mapZones}
            selectedId={selectedId}
            onSelect={(spot) => setSelectedId(spot?.id ?? null)}
          />
        ) : (
          <div className="h-full overflow-y-auto">
            <ZoneList
              zones={mapZones}
              selectedId={selectedId}
              onSelect={(spot) => setSelectedId(spot.id)}
            />
          </div>
        )}
        {selectedZone && selectedSpot && (
          <SpotPanel
            key={selectedSpot.id}
            spot={selectedSpot}
            zone={selectedZone.zone}
            confirmed={confirmed?.spot_id === selectedSpot.id ? confirmed : null}
            onBooked={(booking) => {
              // Also when it is the alternative spot that was booked.
              setConfirmed(booking);
              setSelectedId(booking.spot_id);
            }}
            onClose={() => {
              setSelectedId(null);
              setConfirmed(null);
            }}
          />
        )}
      </div>
    </div>
  );
}
