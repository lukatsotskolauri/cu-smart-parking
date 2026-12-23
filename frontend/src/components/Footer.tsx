import { useTranslation } from 'react-i18next';
import { Logo } from './Logo';

/** Closes the map page: whose parking it is and where to drive in. */
export function Footer() {
  const { t } = useTranslation();
  return (
    <footer className="mt-8 flex shrink-0 flex-col items-center justify-between gap-x-6 gap-y-3 border-t border-line bg-surface-raised px-4 py-6 text-center text-sm sm:flex-row sm:px-6 sm:text-left">
      <p className="flex items-center gap-2.5 font-semibold">
        <Logo />
        {t('app.title')}
      </p>
      <p className="text-fg-muted">{t('search.gate')}</p>
    </footer>
  );
}
