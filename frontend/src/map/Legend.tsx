import { useTranslation } from 'react-i18next';
import { StatusGlyph, TypeGlyph } from './glyphs';
import { STATUS_STYLE, STATUSES } from './status';

const ITEM = 'flex min-w-0 items-center gap-1.5 text-xs font-semibold';
const DOT = 'grid size-5 shrink-0 place-items-center rounded-full';

/** The dots carry the symbols of the spots on the map. */
export function Legend({ isColumn = false }: { isColumn?: boolean }) {
  const { t } = useTranslation();
  return (
    <ul
      aria-label={t('status.legend')}
      className={`grid gap-y-1.5 ${isColumn ? '' : 'grid-cols-2 gap-x-3 sm:flex sm:flex-wrap sm:gap-x-4'}`}
    >
      {STATUSES.map((status) => (
        <li key={status} className={ITEM}>
          <span className={`${DOT} ${STATUS_STYLE[status].badge}`}>
            <StatusGlyph status={status} size={12} />
          </span>
          <span className="truncate">{t(`status.${status}`)}</span>
        </li>
      ))}
      <li className={ITEM}>
        <span className={`${DOT} border-2 border-vip text-vip`}>
          <TypeGlyph type="vip" size={11} />
        </span>
        <span className="truncate">{t('spot.vipLegend')}</span>
      </li>
    </ul>
  );
}
