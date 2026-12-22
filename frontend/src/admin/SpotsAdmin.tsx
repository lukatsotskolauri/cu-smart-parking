import { useTranslation } from 'react-i18next';
import { useAdminSpots, useChangeSpot, useChangeZone, type AdminSpot } from '../api/admin';
import { zoneName, type SpotType } from '../api/parking';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { STATUS_STYLE } from '../map/status';
import { Card } from './parts';

const TYPES: SpotType[] = ['regular', 'vip', 'disabled', 'staff', 'ev'];

/** Open and close sections and spots, and change the type of a spot. */
export function SpotsAdmin() {
  const { t, i18n } = useTranslation();
  const zones = useAdminSpots();
  const changeZone = useChangeZone();
  const error = changeZone.error;

  if (zones.error) return <ErrorState error={zones.error} onRetry={() => void zones.refetch()} />;
  if (!zones.data) return <LoadingState />;
  if (zones.data.length === 0) return <EmptyState icon="map" text={t('map.empty')} />;
  return (
    <div className="grid gap-4">
      <p className="text-sm text-fg-muted">{t('admin.spots.intro')}</p>
      {error && <ErrorState error={error} />}
      {zones.data.map((zone) => {
        const open = zone.spots.filter((s) => s.is_active).length;
        return (
          <Card
            key={zone.id}
            title={`${zone.code} · ${zoneName(zone, i18n.language)}`}
            badge={
              <span className="text-sm font-normal text-fg-muted">
                {t('admin.spots.open', { open, total: zone.spots.length })}
              </span>
            }
          >
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={changeZone.isPending || open === 0}
                onClick={() => changeZone.mutate({ id: zone.id, is_active: false })}
                className="min-h-10 rounded-lg border border-danger px-3 text-sm font-semibold text-danger"
              >
                {t('admin.spots.closeZone', { zone: zone.code })}
              </button>
              <button
                type="button"
                disabled={changeZone.isPending || open === zone.spots.length}
                onClick={() => changeZone.mutate({ id: zone.id, is_active: true })}
                className="min-h-10 rounded-lg border border-line px-3 text-sm font-semibold hover:bg-surface"
              >
                {t('admin.spots.openZone', { zone: zone.code })}
              </button>
            </div>
            <ul className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
              {zone.spots.map((spot) => (
                <SpotRow key={spot.id} spot={spot} />
              ))}
            </ul>
          </Card>
        );
      })}
    </div>
  );
}

function SpotRow({ spot }: { spot: AdminSpot }) {
  const { t } = useTranslation();
  const change = useChangeSpot();
  return (
    <li
      className={`flex items-center gap-2 rounded-lg border p-2 ${
        spot.type === 'vip' ? 'border-vip' : 'border-line'
      } ${spot.is_active ? '' : 'border-dashed opacity-70'}`}
    >
      <span className="min-w-16 font-semibold">{spot.code}</span>
      {spot.status ? (
        <span
          className={`rounded-md px-1.5 text-xs font-semibold ${STATUS_STYLE[spot.status].badge}`}
        >
          {t(`status.${spot.status}`)}
        </span>
      ) : (
        <span className="text-xs text-fg-muted">{t('admin.spots.closed')}</span>
      )}
      <select
        aria-label={t('admin.spots.typeOf', { spot: spot.code })}
        value={spot.type}
        disabled={change.isPending}
        onChange={(e) => change.mutate({ id: spot.id, type: e.target.value as SpotType })}
        className="ml-auto min-h-10 min-w-0 rounded-lg border border-line bg-surface px-1 text-sm"
      >
        {TYPES.map((type) => (
          <option key={type} value={type}>
            {t(`spot.types.${type}`)}
          </option>
        ))}
      </select>
      <button
        type="button"
        role="switch"
        aria-checked={spot.is_active}
        aria-label={t('admin.spots.activeOf', { spot: spot.code })}
        disabled={change.isPending}
        onClick={() => change.mutate({ id: spot.id, is_active: !spot.is_active })}
        className="min-h-10 shrink-0 rounded-lg border border-line px-2 text-sm font-semibold hover:bg-surface"
      >
        {t(spot.is_active ? 'admin.spots.close' : 'admin.spots.open1')}
      </button>
    </li>
  );
}
