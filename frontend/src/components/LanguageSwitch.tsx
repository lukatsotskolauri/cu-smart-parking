import { useTranslation } from 'react-i18next';
import { LANGUAGES } from '../i18n';
import { useUiStore } from '../stores/ui';

/** Georgian or English; the choice is kept on this device. */
export function LanguageSwitch() {
  const { t } = useTranslation();
  const { language, setLanguage } = useUiStore();
  return (
    <div
      role="group"
      aria-label={t('language.label')}
      className="flex items-center overflow-hidden rounded-lg border border-line"
    >
      {LANGUAGES.map((lng) => (
        <button
          key={lng}
          type="button"
          lang={lng}
          onClick={() => setLanguage(lng)}
          aria-pressed={language === lng}
          className={`size-11 text-sm font-semibold uppercase ${
            language === lng ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
          }`}
        >
          {lng}
        </button>
      ))}
    </div>
  );
}
