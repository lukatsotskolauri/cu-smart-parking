import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useLiveStatuses } from '../api/live';
import { useAllSpots, useCampus, useZones } from '../api/parking';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { Legend } from '../map/Legend';
import { MapCanvas } from '../map/MapCanvas';
import { buildMapLots, buildMapZones } from '../map/geometry';

/** The campus map with the live statuses, as on the map page, but without booking. */
export function LiveMap() {
  const { t } = useTranslation();
  const live = useLiveStatuses();
  const zones = useZones(live !== null);
  const campus = useCampus();
  const { zoneSpots, error: spotsError, refetch } = useAllSpots(zones.data, live !== null);
  const mapZones = useMemo(
    () => buildMapZones(zones.data ?? [], zoneSpots, live),
    [zones.data, zoneSpots, live],
  );
  const mapLots = useMemo(
    () => buildMapLots(campus.data?.lots ?? [], mapZones),
    [campus.data, mapZones],
  );
  const error = zones.error ?? campus.error ?? spotsError;
  const isComplete =
    zones.data !== undefined && campus.data !== undefined && zoneSpots.length === zones.data.length;

  if (error)
    return (
      <div className="p-4">
        <ErrorState
          error={error}
          onRetry={() => {
            void zones.refetch();
            void campus.refetch();
            refetch();
          }}
        />
      </div>
    );
  if (!isComplete || !campus.data) return <LoadingState />;
  if (mapLots.length === 0) return <EmptyState icon="map" text={t('map.empty')} />;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3 py-2">
        <Legend />
        <span role="status" className="flex items-center gap-1.5 text-sm text-fg-muted">
          <span
            aria-hidden="true"
            className={`size-2 rounded-full ${live ? 'bg-status-free' : 'border border-fg-muted'}`}
          />
          {t(live ? 'map.live' : 'map.reconnecting')}
        </span>
      </div>
      <div className="relative flex min-h-0 flex-1">
        <MapCanvas
          campus={campus.data}
          lots={mapLots}
          selectedId={null}
          onSelect={() => undefined}
          route={null}
        />
      </div>
    </div>
  );
}
