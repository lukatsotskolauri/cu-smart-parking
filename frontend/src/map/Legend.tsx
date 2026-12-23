import { useTranslation } from 'react-i18next';
import { StatusGlyph, TypeGlyph } from './glyphs';
import { STATUS_STYLE, STATUSES } from './status';

export function Legend() {
  const { t } = useTranslation();
  return (
    <ul
      aria-label={t('status.legend')}
      className="grid grid-cols-[4fr_5fr] gap-1.5 sm:flex sm:flex-wrap"
    >
      {STATUSES.map((status) => (
        <li
          key={status}
          className={`flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold ${STATUS_STYLE[status].badge}`}
        >
          <StatusGlyph status={status} size="1.1em" />
          <span className="truncate">{t(`status.${status}`)}</span>
        </li>
      ))}
      <li className="flex items-center gap-1.5 rounded-md border-2 border-vip px-2 py-0.5 text-xs font-semibold">
        <span className="text-vip">
          <TypeGlyph type="vip" size="1.1em" />
        </span>
        <span className="truncate">{t('spot.vipLegend')}</span>
      </li>
    </ul>
  );
}
