import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useRecommendations } from '../api/agent';
import { AgentRecommendation } from '../components/AgentRecommendation';
import { Icon } from '../components/Icon';
import { ErrorState } from '../components/States';
import { SuccessCheck } from '../components/SuccessCheck';
import { useSessionStore } from '../stores/session';

/** "Recommended for you": the best advice of the assistant; the others one tap away. */
export function AssistantCard() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const { data, error, isPending, refetch } = useRecommendations();
  const [showAll, setShowAll] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  if (!isLoggedIn) return null;

  const items = data?.recommendations ?? [];
  const shown = showAll ? items : items.slice(0, 1);
  return (
    <section
      aria-labelledby="assistant-title"
      className="grid gap-1.5 content-start rounded-card border border-accent/30 bg-surface-raised bg-hero-soft p-2.5 shadow-card"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="assistant-title" className="flex items-center gap-1.5 text-sm font-bold">
          <span className="grid size-7 place-items-center rounded-full bg-accent text-accent-fg">
            <Icon name="assistant" className="size-4" />
          </span>
          {t('agent.title')}
        </h2>
        {items.length > 1 && (
          <button
            type="button"
            aria-expanded={showAll}
            onClick={() => setShowAll(!showAll)}
            className="min-h-11 shrink-0 whitespace-nowrap rounded-control bg-surface-raised/85 px-3 text-sm font-semibold text-accent-soft-fg hover:bg-surface-raised"
          >
            {showAll ? t('agent.less') : t('agent.more', { count: items.length - 1 })}
          </button>
        )}
      </div>
      {done && (
        <p role="status" className="flex items-center gap-2 text-sm font-semibold">
          <SuccessCheck className="size-6" />
          {done}
        </p>
      )}
      {isPending ? (
        <div className="grid gap-2 rounded-control border border-line bg-surface-raised p-3">
          <p role="status" className="text-sm text-fg-muted">
            {t('agent.thinking')}
          </p>
          <div className="skeleton h-4 w-2/3" />
          <div className="skeleton h-4 w-2/5" />
        </div>
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : items.length === 0 ? (
        <p className="text-sm">{t('agent.nothing')}</p>
      ) : (
        <div className="grid stagger gap-2">
          {shown.map((item) => (
            <AgentRecommendation
              key={`${item.kind}-${item.booking_id ?? item.start}`}
              item={item}
              onDone={setDone}
              compact
            />
          ))}
        </div>
      )}
    </section>
  );
}
