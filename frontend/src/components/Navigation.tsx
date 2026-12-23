import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router';
import { useSessionStore } from '../stores/session';
import { Icon, type IconName } from './Icon';

const ITEMS: { to: string; key: IconName & string; adminOnly?: boolean }[] = [
  { to: '/', key: 'map' },
  { to: '/bookings', key: 'bookings' },
  { to: '/schedule', key: 'schedule' },
  { to: '/profile', key: 'profile' },
  { to: '/admin', key: 'admin', adminOnly: true },
];

/** Bottom bar on phones, narrow rail on tablets, full sidebar on laptops. */
export function Navigation() {
  const { t } = useTranslation();
  const isAdmin = useSessionStore((s) => s.user?.role === 'admin');

  return (
    <nav
      data-app-chrome
      aria-label={t('nav.label')}
      className="z-10 order-last shrink-0 border-t border-line bg-surface-raised pb-[env(safe-area-inset-bottom)] md:order-first md:w-24 md:border-t-0 md:border-r md:p-2 md:pt-16 lg:w-56 lg:p-3 lg:pt-17"
    >
      <ul className="flex md:flex-col md:gap-1">
        {ITEMS.filter((item) => !item.adminOnly || isAdmin).map(({ to, key }) => (
          <li key={key} className="min-w-0 flex-auto">
            <NavLink
              to={to}
              className={({ isActive }) =>
                `flex h-14 flex-col items-center justify-center gap-0.5 px-0.5 text-[11px] font-semibold transition-colors md:h-16 md:rounded-control lg:h-11 lg:flex-row lg:justify-start lg:gap-3 lg:px-3 lg:text-sm ${
                  isActive
                    ? 'text-accent md:bg-accent-soft md:text-accent-soft-fg'
                    : 'text-fg-muted hover:text-fg md:hover:bg-surface'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={`rounded-full px-3 py-0.5 transition-colors md:bg-transparent md:p-0 ${isActive ? 'bg-accent-soft' : ''}`}
                  >
                    <Icon name={key} />
                  </span>
                  <span className="max-w-full truncate">{t(`nav.${key}`)}</span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
