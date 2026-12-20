import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <main className="mx-auto max-w-5xl px-4 py-12 text-center sm:px-6">
      <h2 className="mb-4 text-xl font-bold">{t('notFound.title')}</h2>
      <Link to="/" className="font-semibold text-accent underline">
        {t('notFound.back')}
      </Link>
    </main>
  );
}
