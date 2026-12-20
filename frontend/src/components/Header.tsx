import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { LANGUAGES } from '../i18n';
import { useSessionStore } from '../stores/session';
import { useUiStore } from '../stores/ui';

export function Header() {
  const { t } = useTranslation();
  const { theme, toggleTheme, language, setLanguage } = useUiStore();
  const { user, signOut } = useSessionStore();
  const queryClient = useQueryClient();

  return (
    <header className="border-b border-line bg-surface-raised">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="min-w-0">
          <h1 className="truncate text-lg font-bold sm:text-xl">{t('app.title')}</h1>
          <p className="text-sm text-fg-muted">{t('app.subtitle')}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label={t('language.label')}
            className="flex rounded-lg border border-line p-0.5"
          >
            {LANGUAGES.map((lng) => (
              <button
                key={lng}
                type="button"
                onClick={() => setLanguage(lng)}
                aria-pressed={language === lng}
                className={`rounded-md px-2.5 py-1.5 text-sm font-semibold transition-colors ${
                  language === lng ? 'bg-accent text-surface-raised' : 'text-fg-muted hover:text-fg'
                }`}
              >
                {t(`language.${lng}`)}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={t('theme.toggle')}
            title={t('theme.toggle')}
            className="rounded-lg border border-line px-3 py-1.5 text-sm font-semibold hover:bg-surface"
          >
            <span aria-hidden="true">{theme === 'dark' ? '☾ ' : '☀ '}</span>
            {t(theme === 'dark' ? 'theme.dark' : 'theme.light')}
          </button>
          {user ? (
            <>
              <span className="max-w-40 truncate text-sm font-semibold" title={user.email}>
                {user.full_name}
              </span>
              <button
                type="button"
                onClick={() => {
                  signOut();
                  queryClient.clear();
                }}
                className="rounded-lg border border-line px-3 py-1.5 text-sm font-semibold hover:bg-surface"
              >
                {t('auth.logout')}
              </button>
            </>
          ) : (
            <Link
              to="/login"
              className="rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-surface-raised"
            >
              {t('auth.login')}
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
