import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useLogin } from '../api/auth';
import { CampusArt } from '../components/CampusArt';
import { Icon, type IconName } from '../components/Icon';
import { LanguageSwitch } from '../components/LanguageSwitch';
import { Logo } from '../components/Logo';
import { ErrorState } from '../components/States';
import { ThemeSwitch } from '../components/ThemeSwitch';
import { SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON, SMALL_BUTTON } from '../components/buttons';

/** The same as `demo_users` in `backend/app/datasources/mock/config.py`. */
const DEMO_ACCOUNTS = {
  student: { email: 'student@cu.example', password: 'student123' },
  staff: { email: 'staff@cu.example', password: 'staff123' },
  vip: { email: 'vip@cu.example', password: 'vip123' },
  admin: { email: 'admin@cu.example', password: 'admin123' },
} as const;

const ACCOUNT_ICONS: Record<keyof typeof DEMO_ACCOUNTS, IconName> = {
  student: 'user',
  staff: 'briefcase',
  vip: 'crown',
  admin: 'admin',
};

const FIELD = 'h-12 w-full rounded-control border border-line bg-surface px-3 text-base';
const LINK = 'min-h-11 font-semibold text-accent hover:underline';

/** After a login `App` leaves this page: admins go to the dashboard, everybody else to the map. */
export function LoginPage() {
  const { t } = useTranslation();
  const login = useLogin();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [unavailable, setUnavailable] = useState(false);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate({ email, password });
  };

  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <section className="relative hidden flex-col justify-between gap-10 overflow-hidden bg-hero p-12 text-hero-fg lg:flex">
        <CampusArt className="stroke-hero-line opacity-40" />
        <p className="relative flex items-center gap-3 text-section font-bold">
          <Logo className="h-11 ring-2 ring-hero-fg/40" />
          {t('app.title')}
        </p>
        <div className="stagger relative grid max-w-xl gap-4">
          <h2 className="text-4xl leading-tight font-bold">{t('auth.headline')}</h2>
          <p className="text-section text-hero-fg/90">{t('auth.intro')}</p>
        </div>
      </section>

      <main className="relative isolate flex flex-col overflow-hidden px-4 py-4 sm:px-8">
        <CampusArt className="-z-10 stroke-brand-200 opacity-60 lg:hidden dark:stroke-brand-900" />
        <div className="flex justify-end gap-2">
          <LanguageSwitch />
          <ThemeSwitch />
        </div>
        <div className="stagger m-auto grid w-full max-w-md gap-6 py-6">
          <div className="grid gap-3">
            <Logo className="h-14 justify-self-start" />
            <h1 className="text-page font-bold tracking-tight">{t('auth.title')}</h1>
            <p className="text-fg-muted lg:hidden">{t('app.title')}</p>
          </div>

          <form onSubmit={submit} className="card grid gap-4 p-4 sm:p-6">
            <label className="grid gap-1 text-sm font-semibold">
              {t('auth.email')}
              <input
                type="email"
                required
                maxLength={254}
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={FIELD}
              />
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              {t('auth.password')}
              <input
                type="password"
                required
                maxLength={100}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={FIELD}
              />
            </label>
            {login.error && <ErrorState error={login.error} />}
            <button type="submit" disabled={login.isPending} className={PRIMARY_BUTTON}>
              {t('auth.signIn')}
            </button>
            <div className="flex flex-wrap justify-between gap-x-4 text-sm">
              <button type="button" onClick={() => setUnavailable(true)} className={LINK}>
                {t('auth.forgot')}
              </button>
              <button type="button" onClick={() => setUnavailable(true)} className={LINK}>
                {t('auth.register')}
              </button>
            </div>
            <p role="status" className="flex flex-wrap items-center gap-2 text-sm empty:hidden">
              {unavailable && (
                <>
                  <SimulatedBadge /> {t('auth.unavailable')}
                </>
              )}
            </p>
          </form>

          <section aria-labelledby="demo-accounts" className="grid gap-3 card p-4">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="demo-accounts" className="font-bold">
                {t('auth.demo.title')}
              </h2>
              <SimulatedBadge />
            </div>
            <div className="grid grid-cols-2 gap-2">
              {(Object.keys(DEMO_ACCOUNTS) as (keyof typeof DEMO_ACCOUNTS)[]).map((account) => (
                <button
                  key={account}
                  type="button"
                  disabled={login.isPending}
                  onClick={() => login.mutate(DEMO_ACCOUNTS[account])}
                  className={`flex items-center justify-center gap-2 px-2! max-sm:[&>svg]:hidden ${SMALL_BUTTON}`}
                >
                  <Icon name={ACCOUNT_ICONS[account]} className="size-4" />
                  {t(`auth.demo.${account}`)}
                </button>
              ))}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
