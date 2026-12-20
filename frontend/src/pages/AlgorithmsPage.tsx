import { useTranslation } from 'react-i18next';
import { ComingSoon } from '../components/ComingSoon';
import { PageShell } from '../components/PageShell';

export function AlgorithmsPage() {
  const { t } = useTranslation();
  return (
    <PageShell title={t('nav.algorithms')}>
      <ComingSoon icon="algorithms" text={t('pages.algorithms')} />
    </PageShell>
  );
}
