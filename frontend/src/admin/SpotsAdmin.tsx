import { useTranslation } from 'react-i18next';
import { useAdminSpots, useChangeSpot, useChangeZone, type AdminSpot } from '../api/admin';
import { zoneName, type SpotType } from '../api/parking';
import { EmptyState, ErrorState, LoadingState } from '../components/States';
import { StatusChip } from '../components/StatusChip';
import { SMALL_BUTTON } from '../components/buttons';
import { Card } from './parts';

const TYPES: SpotType[] = ['regular', 'vip', 'disabled', 'staff', 'ev'];

/** Open and close sections and spots, and change the type of a spot. */
export function SpotsAdmin() {
  const { t, i18n } = useTranslation();
  const zones = useAdminSpots();
  const changeZone = useChangeZone();
  const error = changeZone.error;

  if (zones.error) return <ErrorState error={zones.error} onRetry={() => void zones.refetch()} />;
  if (!zones.data) return <LoadingState shape="cards" />;
  if (zones.data.length === 0) return <EmptyState art="map" text={t('map.empty')} />;
  return (
    <div className="stagger grid gap-4">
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
                className={`${SMALL_BUTTON} border-danger/50 text-danger`}
              >
                {t('admin.spots.closeZone', { zone: zone.code })}
              </button>
              <button
                type="button"
                disabled={changeZone.isPending || open === zone.spots.length}
                onClick={() => changeZone.mutate({ id: zone.id, is_active: true })}
                className={SMALL_BUTTON}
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
      className={`flex min-w-0 flex-wrap items-center gap-2 rounded-control border p-2 ${
        spot.type === 'vip' ? 'border-vip' : 'border-line'
      } ${spot.is_active ? '' : 'border-dashed opacity-70'}`}
    >
      <div className="flex w-full items-center justify-between gap-2 px-1">
        <span className="font-semibold">{spot.code}</span>
        {spot.status ? (
          <StatusChip status={spot.status}>{t(`status.${spot.status}`)}</StatusChip>
        ) : (
          <span className="text-xs text-fg-muted">{t('admin.spots.closed')}</span>
        )}
      </div>
      <select
        aria-label={t('admin.spots.typeOf', { spot: spot.code })}
        value={spot.type}
        disabled={change.isPending}
        onChange={(e) => change.mutate({ id: spot.id, type: e.target.value as SpotType })}
        className="min-h-11 min-w-0 flex-1 rounded-control border border-line bg-surface px-1 text-sm"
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
        className={`shrink-0 ${SMALL_BUTTON} px-2!`}
      >
        {t(spot.is_active ? 'admin.spots.close' : 'admin.spots.open1')}
      </button>
    </li>
  );
}
