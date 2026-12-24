import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ClockWidget } from './ClockWidget';
import { LanguageSwitch } from './LanguageSwitch';
import { Logo } from './Logo';
import { NotificationBell } from './NotificationBell';
import { ThemeSwitch } from './ThemeSwitch';
import { UserMenu } from './UserMenu';

export function TopBar() {
  const { t } = useTranslation();

  return (
    <header
      data-app-chrome
      className="absolute inset-x-0 top-0 z-20 flex h-14 items-center gap-1.5 border-b border-line bg-glass px-2 sm:gap-2 sm:px-4"
    >
      <Link to="/" aria-label={t('app.title')} className="mr-auto flex min-w-0 items-center gap-2">
        <Logo />
        <span className="hidden truncate font-bold sm:block lg:hidden">{t('app.short')}</span>
        <span className="hidden truncate font-bold lg:block">{t('app.title')}</span>
      </Link>

      <ClockWidget />
      <LanguageSwitch />
      <ThemeSwitch />
      <NotificationBell />
      <UserMenu />
    </header>
  );
}
