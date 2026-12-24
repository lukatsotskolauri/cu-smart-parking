import { useTranslation } from 'react-i18next';
import type { GraphNode, Wish } from '../api/search';

const SELECT =
  'h-11 w-full min-w-0 rounded-control border border-line bg-surface px-2 text-base md:text-sm';

interface Props {
  wish: Wish;
  onChange: (wish: Wish) => void;
  entrances: GraphNode[];
  zoneCodes: string[];
}

/** Where the driver comes in and where they would like to park. */
export function WishFields({ wish, onChange, entrances, zoneCodes }: Props) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-2 gap-2 text-sm">
      <label className="grid min-w-0 gap-1">
        {t('search.entrance')}
        <select
          value={wish.entrance}
          onChange={(e) => onChange({ ...wish, entrance: e.target.value })}
          className={SELECT}
        >
          {entrances.map(({ code }, index) => (
            <option key={code} value={code}>
              {entrances.length === 1
                ? t('search.gate')
                : t('search.entranceName', { number: index + 1 })}
            </option>
          ))}
        </select>
      </label>
      <label className="grid min-w-0 gap-1">
        {t('spot.zone')}
        <select
          value={wish.zone ?? ''}
          onChange={(e) => onChange({ ...wish, zone: e.target.value || null })}
          className={SELECT}
        >
          <option value="">{t('search.anyZone')}</option>
          {zoneCodes.map((code) => (
            <option key={code} value={code}>
              {t('map.zone', { code })}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
