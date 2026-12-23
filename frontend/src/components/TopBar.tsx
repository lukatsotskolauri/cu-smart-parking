import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useSessionStore } from '../stores/session';
import { ClockWidget } from './ClockWidget';
import { LanguageSwitch } from './LanguageSwitch';
import { Logo } from './Logo';
import { NotificationBell } from './NotificationBell';
import { Popover } from './Popover';
import { ThemeSwitch } from './ThemeSwitch';

export function TopBar() {
  const { t } = useTranslation();

  return (
    <header className="relative z-20 flex h-14 shrink-0 items-center gap-1.5 border-b border-line bg-surface-raised px-2 sm:gap-2 sm:px-4">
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

function UserMenu() {
  const { t } = useTranslation();
  const { user, signOut } = useSessionStore();
  const queryClient = useQueryClient();

  if (!user) return null; // on the way to the login page
  const initials = user.full_name
    .split(' ')
    .map((part) => part[0])
    .join('');
  return (
    <Popover
      label={t('auth.menu')}
      buttonClassName="flex size-11 items-center justify-center rounded-full bg-accent text-sm font-bold text-accent-fg"
      button={initials}
    >
      {(close) => (
        <div className="grid gap-3">
          <div>
            <p className="font-bold">{user.full_name}</p>
            <p className="text-sm text-fg-muted">
              {t(`auth.roles.${user.role}`)} · {user.plate_number}
            </p>
            <p className="truncate text-sm text-fg-muted">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={() => {
              close();
              signOut();
              queryClient.removeQueries({ queryKey: ['me'] });
            }}
            className="min-h-11 rounded-lg border border-line text-sm font-semibold hover:bg-surface"
          >
            {t('auth.logout')}
          </button>
        </div>
      )}
    </Popover>
  );
}
