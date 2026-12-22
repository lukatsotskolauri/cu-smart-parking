import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router';
import { useHealth } from '../api/health';
import { useSessionStore } from '../stores/session';
import { Icon, type IconName } from './Icon';

type Access = 'admin' | 'demo';

const ITEMS: { to: string; key: IconName & string; only?: Access }[] = [
  { to: '/', key: 'map' },
  { to: '/bookings', key: 'bookings' },
  { to: '/schedule', key: 'schedule' },
  { to: '/forecast', key: 'forecast' },
  { to: '/simulation', key: 'simulation', only: 'demo' },
  { to: '/admin', key: 'admin', only: 'admin' },
];

/** Bottom bar on phones, narrow rail on tablets, full sidebar on laptops. */
export function Navigation() {
  const { t } = useTranslation();
  const isAdmin = useSessionStore((s) => s.user?.role === 'admin');
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const isDemo = useHealth().data?.demo_mode ?? false;
  // The simulator: for admins, and in demo mode for everybody who is signed in.
  const allowed = (only?: Access) => !only || isAdmin || (only === 'demo' && isDemo && isLoggedIn);

  return (
    <nav
      aria-label={t('nav.label')}
      className="z-10 order-last shrink-0 border-t border-line bg-surface-raised pb-[env(safe-area-inset-bottom)] md:order-first md:w-24 md:border-t-0 md:border-r md:p-2 lg:w-56 lg:p-3"
    >
      <ul className="flex md:flex-col md:gap-1">
        {ITEMS.filter((item) => allowed(item.only)).map(({ to, key }) => (
          <li key={key} className="min-w-0 flex-auto">
            <NavLink
              to={to}
              className={({ isActive }) =>
                `flex h-14 flex-col items-center justify-center gap-0.5 px-0.5 text-[11px] font-semibold md:h-16 md:rounded-lg lg:h-11 lg:flex-row lg:justify-start lg:gap-3 lg:px-3 lg:text-sm ${
                  isActive
                    ? 'text-accent md:bg-accent md:text-accent-fg'
                    : 'text-fg-muted hover:text-fg md:hover:bg-surface'
                }`
              }
            >
              <Icon name={key} />
              <span className="max-w-full truncate">{t(`nav.${key}`)}</span>
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
