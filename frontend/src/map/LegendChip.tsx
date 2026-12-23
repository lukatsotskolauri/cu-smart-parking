import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Icon } from '../components/Icon';
import { Legend } from './Legend';

/** The legend over the map, which folds into a small button. */
export function LegendChip({ startsOpen }: { startsOpen: boolean }) {
  const { t } = useTranslation();
  const [isOpen, setOpen] = useState(startsOpen);
  const id = useId();
  return (
    <div className="glass-panel rounded-card">
      {isOpen && (
        <div id={id} className="max-w-64 animate-enter px-3 pt-3">
          <Legend isColumn />
          {/* Open from the start it stays small, so that it covers no lot. */}
          {!startsOpen && (
            <p className="mt-2 text-xs text-fg-muted">
              {t('map.hint')} {t('map.loadHint')}
            </p>
          )}
        </div>
      )}
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={isOpen ? id : undefined}
        onClick={() => setOpen(!isOpen)}
        className="flex h-11 items-center gap-1.5 rounded-card px-3 text-sm font-semibold"
      >
        <Icon name="info" className="size-4" />
        <span className="max-sm:sr-only">{t('map.legend')}</span>
        <Icon
          name="chevron"
          className={`size-4 transition-transform duration-200 ${isOpen ? '' : 'rotate-180'}`}
        />
      </button>
    </div>
  );
}
