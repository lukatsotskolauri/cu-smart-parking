import { useTranslation } from 'react-i18next';
import type { Explanation } from '../api/client';

/** Picks the current language of a text that comes from the server. */
export function useExplain() {
  const { i18n } = useTranslation();
  return (text: Explanation) => (i18n.language === 'ka' ? text.ka : text.en);
}
