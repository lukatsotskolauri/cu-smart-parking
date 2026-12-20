import { useTranslation } from 'react-i18next';
import { StatusGlyph } from './glyphs';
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
    </ul>
  );
}
