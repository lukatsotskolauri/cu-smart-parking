import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { errorText } from '../api/client';
import { Icon, type IconName } from './Icon';
import { PRIMARY_BUTTON } from './buttons';

export function LoadingState() {
  const { t } = useTranslation();
  return (
    <p role="status" className="p-6 text-center text-fg-muted">
      {t('common.loading')}
    </p>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
      <p role="alert" className="font-semibold text-danger">
        {errorText(t, error)}
      </p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="min-h-10 rounded-lg border border-line px-3 font-semibold hover:bg-surface"
        >
          {t('common.retry')}
        </button>
      )}
    </div>
  );
}

interface EmptyProps {
  icon: IconName;
  text: string;
  /** What the user can do about it. */
  children?: ReactNode;
}

export function EmptyState({ icon, text, children }: EmptyProps) {
  return (
    <section className="grid justify-items-center gap-4 rounded-xl border border-line bg-surface-raised px-4 py-12 text-center">
      <Icon name={icon} className="size-10 text-fg-muted" />
      <p className="max-w-md">{text}</p>
      {children}
    </section>
  );
}

export function LoginNeeded({ from, text }: { from: string; text: string }) {
  const { t } = useTranslation();
  return (
    <EmptyState icon="user" text={text}>
      <Link to="/login" state={{ from }} className={PRIMARY_BUTTON}>
        {t('auth.login')}
      </Link>
    </EmptyState>
  );
}
