import { useTranslation } from 'react-i18next';
import { zoneLoad, zoneName, type Spot } from '../api/parking';
import { Countdown } from '../components/Countdown';
import { TypeGlyph, VipMark } from './glyphs';
import { STATUS_STYLE } from './status';
import type { MapZone } from './geometry';

interface Props {
  zones: MapZone[];
  selectedId: number | null;
  onSelect: (spot: Spot) => void;
}

/** The map as text: every zone with its spots that are or soon become free, nearest zone first. */
export function ZoneList({ zones, selectedId, onSelect }: Props) {
  const { t, i18n } = useTranslation();
  const nearestFirst = [...zones].sort(
    (a, b) => a.zone.entrance_distance_m - b.zone.entrance_distance_m,
  );
  return (
    <ul className="grid items-start gap-3 p-3 pb-72 sm:p-4 sm:pb-72 lg:grid-cols-2">
      {nearestFirst.map(({ zone, spots }) => {
        const free = spots.filter((s) => s.status === 'free');
        const leaving = spots.filter((s) => s.status === 'leaving_soon');
        const load = zoneLoad(zone);
        return (
          <li key={zone.id} className="rounded-xl border border-line bg-surface-raised">
            <details>
              <summary className="cursor-pointer rounded-xl p-4">
                <h2 className="inline font-bold">
                  {t('map.zone', { code: zone.code })}: {zoneName(zone, i18n.language)}
                </h2>
                <p className="mt-1 flex flex-wrap gap-x-4 text-sm text-fg-muted">
                  <span className="font-semibold text-fg">
                    {t('map.free', { count: free.length })}
                  </span>
                  {leaving.length > 0 && <span>{t('map.leaving', { count: leaving.length })}</span>}
                  <span>{t('map.load', { value: load })}</span>
                  <span>{t('map.distance', { value: Math.round(zone.entrance_distance_m) })}</span>
                </p>
                <div aria-hidden="true" className="mt-2 h-1.5 overflow-hidden rounded-full bg-line">
                  <div className="h-full bg-fg-muted" style={{ width: `${load}%` }} />
                </div>
              </summary>
              {free.length + leaving.length === 0 ? (
                <p className="px-4 pb-4 text-sm text-fg-muted">{t('map.noFree')}</p>
              ) : (
                <ul className="grid grid-cols-2 gap-2 px-4 pb-4 sm:grid-cols-3">
                  {[...free, ...leaving].map((spot) => (
                    <li key={spot.id}>
                      <button
                        type="button"
                        aria-pressed={spot.id === selectedId}
                        onClick={() => onSelect(spot)}
                        className="h-full w-full rounded-lg border border-line px-3 py-2 text-left hover:border-accent aria-pressed:border-accent"
                      >
                        <span className="flex items-center gap-1.5 font-semibold">
                          {spot.code}
                          {spot.type === 'vip' ? (
                            <VipMark size="1em" />
                          ) : (
                            <TypeGlyph type={spot.type} size="1em" />
                          )}
                        </span>
                        <span className="block text-xs text-fg-muted">
                          {t(`spot.types.${spot.type}`)}
                        </span>
                        {spot.leaving_at && (
                          <span
                            className={`mt-1 inline-block rounded-md px-1.5 py-0.5 text-xs font-semibold ${STATUS_STYLE.leaving_soon.badge}`}
                          >
                            <Countdown until={spot.leaving_at} />
                          </span>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </details>
          </li>
        );
      })}
    </ul>
  );
}
