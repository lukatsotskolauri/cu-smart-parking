import { useTranslation } from 'react-i18next';
import { Icon, type IconName } from './Icon';

/** Placeholder for a page that is not built yet. */
export function ComingSoon({ icon, text }: { icon: IconName; text: string }) {
  const { t } = useTranslation();
  return (
    <section className="grid justify-items-center gap-3 rounded-control border border-dashed border-line bg-surface-raised px-4 py-12 text-center">
      <Icon name={icon} className="size-10 text-fg-muted" />
      <p className="max-w-md">{text}</p>
      <span className="rounded-full border border-line px-3 py-1 text-sm font-semibold text-fg-muted">
        {t('common.comingSoon')}
      </span>
    </section>
  );
}
