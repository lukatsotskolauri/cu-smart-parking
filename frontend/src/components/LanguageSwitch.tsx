import { useTranslation } from 'react-i18next';
import { LANGUAGES } from '../i18n';
import { useUiStore } from '../stores/ui';
import { Segmented } from './Segmented';

/** Georgian or English; the choice is kept on this device. */
export function LanguageSwitch() {
  const { t } = useTranslation();
  const { language, setLanguage } = useUiStore();
  return (
    <Segmented
      label={t('language.label')}
      value={language}
      onChange={setLanguage}
      options={LANGUAGES.map((lng) => ({
        value: lng,
        lang: lng,
        content: <span className="uppercase">{lng}</span>,
      }))}
    />
  );
}
