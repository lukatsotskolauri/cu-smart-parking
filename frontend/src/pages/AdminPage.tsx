import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Analytics } from '../admin/Analytics';
import { AuditLog } from '../admin/AuditLog';
import { Dashboard } from '../admin/Dashboard';
import { RulesAdmin } from '../admin/RulesAdmin';
import { SpotsAdmin } from '../admin/SpotsAdmin';
import { TariffsAdmin } from '../admin/TariffsAdmin';
import { UsersAdmin } from '../admin/UsersAdmin';
import { PageShell } from '../components/PageShell';
import { SystemHealth } from '../components/SystemHealth';
import { useSessionStore } from '../stores/session';

const TABS = {
  dashboard: Dashboard,
  analytics: Analytics,
  spots: SpotsAdmin,
  users: UsersAdmin,
  rules: RulesAdmin,
  tariffs: TariffsAdmin,
  audit: AuditLog,
  system: SystemHealth,
} as const;
type Tab = keyof typeof TABS;

/** Hiding the page is only a convenience: admin endpoints must check the role themselves. */
export function AdminPage() {
  const { t } = useTranslation();
  const isAdmin = useSessionStore((s) => s.user?.role === 'admin');
  const [tab, setTab] = useState<Tab>('dashboard');
  const Content = TABS[tab];
  return (
    <PageShell title={t('nav.admin')}>
      {isAdmin ? (
        <>
          <div
            role="tablist"
            aria-label={t('admin.tabs.label')}
            className="-mx-4 flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line px-4 sm:mx-0 sm:px-0"
          >
            {(Object.keys(TABS) as Tab[]).map((key) => (
              <button
                key={key}
                id={`admin-tab-${key}`}
                type="button"
                role="tab"
                aria-selected={tab === key}
                aria-controls="admin-panel"
                onClick={() => setTab(key)}
                className={`min-h-11 shrink-0 border-b-2 px-3 text-sm font-semibold whitespace-nowrap ${
                  tab === key
                    ? 'border-accent text-accent'
                    : 'border-transparent text-fg-muted hover:text-fg'
                }`}
              >
                {t(`admin.tabs.${key}`)}
              </button>
            ))}
          </div>
          <div
            key={tab}
            id="admin-panel"
            role="tabpanel"
            className="animate-enter"
            aria-labelledby={`admin-tab-${tab}`}
          >
            <Content />
          </div>
        </>
      ) : (
        <p>{t('pages.adminOnly')}</p>
      )}
    </PageShell>
  );
}
