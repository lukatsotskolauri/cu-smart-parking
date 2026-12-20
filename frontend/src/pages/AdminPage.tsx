import { useTranslation } from 'react-i18next';
import { ComingSoon } from '../components/ComingSoon';
import { PageShell } from '../components/PageShell';
import { SystemHealth } from '../components/SystemHealth';
import { useSessionStore } from '../stores/session';

/** Hiding the page is only a convenience: admin endpoints must check the role themselves. */
export function AdminPage() {
  const { t } = useTranslation();
  const isAdmin = useSessionStore((s) => s.user?.role === 'admin');
  return (
    <PageShell title={t('nav.admin')}>
      {isAdmin ? (
        <>
          <SystemHealth />
          <ComingSoon icon="admin" text={t('pages.admin')} />
        </>
      ) : (
        <p>{t('pages.adminOnly')}</p>
      )}
    </PageShell>
  );
}
