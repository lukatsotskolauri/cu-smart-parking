import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { Illustration } from '../components/Illustration';
import { PRIMARY_BUTTON } from '../components/buttons';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <div className="stagger mx-auto grid max-w-5xl justify-items-center gap-4 px-4 py-16 text-center sm:px-6">
      <Illustration name="map" />
      <h1 className="text-page font-bold">{t('notFound.title')}</h1>
      <Link to="/" className={PRIMARY_BUTTON}>
        {t('notFound.back')}
      </Link>
    </div>
  );
}
