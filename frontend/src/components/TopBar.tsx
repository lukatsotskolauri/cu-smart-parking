import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';
import { LANGUAGES } from '../i18n';
import { useSessionStore } from '../stores/session';
import { useTheme, useUiStore } from '../stores/ui';
import { ClockWidget } from './ClockWidget';
import { Icon } from './Icon';
import { NotificationBell } from './NotificationBell';
import { Popover } from './Popover';

const ICON_BUTTON =
  'flex size-10 items-center justify-center rounded-lg border border-line hover:bg-surface';

export function TopBar() {
  const { t } = useTranslation();
  const theme = useTheme();
  const { language, setLanguage, setTheme } = useUiStore();
  const toggleLabel = t(theme === 'dark' ? 'theme.toLight' : 'theme.toDark');

  return (
    <header className="relative z-20 flex h-14 shrink-0 items-center gap-1.5 border-b border-line bg-surface-raised px-2 sm:gap-2 sm:px-4">
      <Link to="/" aria-label={t('app.title')} className="mr-auto flex min-w-0 items-center gap-2">
        <svg viewBox="0 0 32 32" aria-hidden="true" className="size-9 shrink-0">
          <rect width="32" height="32" rx="8" className="fill-accent" />
          <path
            d="M12 25V7h6a5.5 5.5 0 0 1 0 11h-6"
            fill="none"
            strokeWidth="3.5"
            strokeLinejoin="round"
            className="stroke-accent-fg"
          />
        </svg>
        <span className="hidden truncate font-bold sm:block lg:hidden">{t('app.short')}</span>
        <span className="hidden truncate font-bold lg:block">{t('app.title')}</span>
      </Link>

      <ClockWidget />
      <div
        role="group"
        aria-label={t('language.label')}
        className="flex h-10 items-center rounded-lg border border-line p-0.5"
      >
        {LANGUAGES.map((lng) => (
          <button
            key={lng}
            type="button"
            lang={lng}
            onClick={() => setLanguage(lng)}
            aria-pressed={language === lng}
            className={`h-full rounded-md px-2 text-sm font-semibold uppercase ${
              language === lng ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:text-fg'
            }`}
          >
            {lng}
          </button>
        ))}
      </div>
      <button
        type="button"
        onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        aria-label={toggleLabel}
        title={toggleLabel}
        className={ICON_BUTTON}
      >
        <Icon name={theme === 'dark' ? 'moon' : 'sun'} />
      </button>
      <NotificationBell />
      <UserMenu />
    </header>
  );
}

function UserMenu() {
  const { t } = useTranslation();
  const { user, signOut } = useSessionStore();
  const queryClient = useQueryClient();
  const { pathname, state } = useLocation();

  if (!user) {
    return (
      <Link
        to="/login"
        state={pathname === '/login' ? state : { from: pathname }}
        aria-label={t('auth.login')}
        className="flex h-10 items-center gap-1.5 rounded-lg bg-accent px-2.5 text-sm font-semibold text-accent-fg"
      >
        <Icon name="user" />
        <span className="hidden sm:inline">{t('auth.login')}</span>
      </Link>
    );
  }
  const initials = user.full_name
    .split(' ')
    .map((part) => part[0])
    .join('');
  return (
    <Popover
      label={t('auth.menu')}
      buttonClassName="flex size-10 items-center justify-center rounded-full bg-accent text-sm font-bold text-accent-fg"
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
            className="min-h-10 rounded-lg border border-line text-sm font-semibold hover:bg-surface"
          >
            {t('auth.logout')}
          </button>
        </div>
      )}
    </Popover>
  );
}
