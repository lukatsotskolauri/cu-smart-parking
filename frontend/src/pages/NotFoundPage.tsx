import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <div className="mx-auto max-w-5xl px-4 py-12 text-center sm:px-6">
      <h1 className="mb-4 text-xl font-bold">{t('notFound.title')}</h1>
      <Link to="/" className="font-semibold text-accent underline">
        {t('notFound.back')}
      </Link>
    </div>
  );
}
