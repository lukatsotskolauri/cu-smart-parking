import { useTranslation } from 'react-i18next';
import { ComingSoon } from '../components/ComingSoon';
import { PageShell } from '../components/PageShell';

export function ForecastPage() {
  const { t } = useTranslation();
  return (
    <PageShell title={t('nav.forecast')}>
      <ComingSoon icon="forecast" text={t('pages.forecast')} />
    </PageShell>
  );
}
