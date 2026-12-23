import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { errorText } from '../api/client';
import { Icon } from './Icon';
import { Illustration, type IllustrationName } from './Illustration';
import { PRIMARY_BUTTON, SMALL_BUTTON } from './buttons';

const BAR = 'skeleton h-4';

/** Grey shapes where the content is going to be. */
const SKELETONS = {
  lines: (
    <div className="grid gap-2.5 py-1">
      <div className={`${BAR} w-11/12`} />
      <div className={`${BAR} w-3/4`} />
      <div className={`${BAR} w-1/2`} />
    </div>
  ),
  list: (
    <div className="grid gap-2">
      {[1, 2, 3, 4].map((n) => (
        <div
          key={n}
          className="flex items-center gap-3 rounded-control border border-line bg-surface-raised p-3"
        >
          <div className="skeleton size-10 shrink-0" />
          <div className="grid flex-1 gap-2">
            <div className={`${BAR} w-2/5`} />
            <div className="skeleton h-3 w-3/5" />
          </div>
          <div className="skeleton h-8 w-16" />
        </div>
      ))}
    </div>
  ),
  cards: (
    <div className="grid gap-4 sm:grid-cols-2">
      {[1, 2].map((n) => (
        <div key={n} className="card grid gap-3 p-5">
          <div className="skeleton h-6 w-1/2" />
          <div className={`${BAR} w-4/5`} />
          <div className={`${BAR} w-3/5`} />
          <div className="skeleton mt-2 h-11" />
        </div>
      ))}
    </div>
  ),
  chart: (
    <div className="grid gap-6 sm:grid-cols-3">
      {[1, 2, 3].map((n) => (
        <div key={n} className="grid gap-2">
          <div className={`${BAR} w-1/2`} />
          <div className="skeleton h-36" />
        </div>
      ))}
    </div>
  ),
  /** The three lots of the campus. */
  map: (
    <div className="relative size-full min-h-80 overflow-hidden bg-map-zone/50">
      <div className="skeleton absolute top-[28%] left-[30%] h-[55%] w-[9%]" />
      <div className="skeleton absolute top-[52%] left-[44%] h-[16%] w-[11%]" />
      <div className="skeleton absolute top-[28%] left-[60%] h-[26%] w-[16%] -rotate-20" />
    </div>
  ),
  square: <div className="skeleton aspect-square w-full" />,
} as const;

export function LoadingState({ shape = 'lines' }: { shape?: keyof typeof SKELETONS }) {
  const { t } = useTranslation();
  return (
    <div role="status" className="grid w-full min-w-0 flex-1 animate-fade">
      <span className="sr-only">{t('common.loading')}</span>
      <div aria-hidden="true">{SKELETONS[shape]}</div>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex animate-fade flex-wrap items-center gap-x-3 gap-y-2 rounded-control bg-danger/10 px-3 py-2 text-sm">
      <Icon name="error" className="size-5 text-danger" />
      <p role="alert" className="min-w-0 flex-1 font-semibold text-danger">
        {errorText(t, error)}
      </p>
      {onRetry && (
        <button type="button" onClick={onRetry} className={`${SMALL_BUTTON} bg-surface-raised`}>
          {t('common.retry')}
        </button>
      )}
    </div>
  );
}

interface EmptyProps {
  art: IllustrationName;
  text: string;
  /** What the user can do about it. */
  children?: ReactNode;
}

export function EmptyState({ art, text, children }: EmptyProps) {
  return (
    <section className="card grid animate-enter justify-items-center gap-4 px-4 py-10 text-center">
      <Illustration name={art} />
      <p className="max-w-md">{text}</p>
      {children}
    </section>
  );
}

export function LoginNeeded({ from, text }: { from: string; text: string }) {
  const { t } = useTranslation();
  return (
    <EmptyState art="parking" text={text}>
      <Link to="/login" state={{ from }} className={PRIMARY_BUTTON}>
        {t('auth.login')}
      </Link>
    </EmptyState>
  );
}
