import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useLogin } from '../api/auth';
import { LanguageSwitch } from '../components/LanguageSwitch';
import { Logo } from '../components/Logo';
import { ErrorState } from '../components/States';
import { ThemeSwitch } from '../components/ThemeSwitch';
import { SimulatedBadge, type AiArea } from '../components/badges';
import { PRIMARY_BUTTON } from '../components/buttons';

/** The same as `demo_users` in `backend/app/datasources/mock/config.py`. */
const DEMO_ACCOUNTS = {
  student: { email: 'student@cu.example', password: 'student123' },
  staff: { email: 'staff@cu.example', password: 'staff123' },
  vip: { email: 'vip@cu.example', password: 'vip123' },
  admin: { email: 'admin@cu.example', password: 'admin123' },
} as const;

const AREAS: AiArea[] = [
  'search',
  'knowledge',
  'uncertainty',
  'optimization',
  'machine_learning',
  'neural_networks',
  'nlp',
];

const FIELD = 'h-12 w-full rounded-lg border border-line bg-surface-raised px-3 text-base';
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
      <section className="hidden flex-col justify-between gap-10 bg-accent p-12 text-accent-fg lg:flex">
        <p className="text-lg font-bold">{t('app.title')}</p>
        <div className="grid max-w-xl gap-4">
          <h2 className="text-4xl leading-tight font-bold">{t('auth.headline')}</h2>
          <p className="text-lg">{t('auth.intro')}</p>
        </div>
        <ul aria-label={t('auth.areas')} className="flex max-w-xl flex-wrap gap-2">
          {AREAS.map((area) => (
            <li
              key={area}
              className="rounded-full border border-accent-fg px-3 py-1 text-sm font-semibold"
            >
              {t(`aiAreas.${area}`)}
            </li>
          ))}
        </ul>
      </section>

      <main className="flex flex-col px-4 py-4 sm:px-8">
        <div className="flex justify-end gap-2">
          <LanguageSwitch />
          <ThemeSwitch />
        </div>
        <div className="m-auto grid w-full max-w-md gap-6 py-6">
          <div className="grid gap-3">
            <Logo className="size-14" />
            <h1 className="text-2xl font-bold">{t('auth.title')}</h1>
            <p className="text-fg-muted lg:hidden">{t('app.title')}</p>
          </div>

          <form onSubmit={submit} className="grid gap-4">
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

          <section
            aria-labelledby="demo-accounts"
            className="grid gap-3 rounded-xl border border-line bg-surface-raised p-4"
          >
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
                  className="min-h-11 rounded-lg border border-line px-2 text-sm font-semibold hover:border-accent hover:bg-surface disabled:opacity-60"
                >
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
