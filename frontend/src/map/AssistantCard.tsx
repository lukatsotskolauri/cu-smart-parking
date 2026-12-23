import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useRecommendations } from '../api/agent';
import { AgentRecommendation } from '../components/AgentRecommendation';
import { Icon } from '../components/Icon';
import { ErrorState } from '../components/States';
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
      className="grid gap-1.5 rounded-xl border border-accent/40 bg-surface-raised p-2"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="assistant-title" className="flex items-center gap-1.5 text-sm font-bold">
          <Icon name="assistant" className="size-4 text-accent" />
          {t('agent.title')}
        </h2>
        {items.length > 1 && (
          <button
            type="button"
            aria-expanded={showAll}
            onClick={() => setShowAll(!showAll)}
            className="min-h-11 rounded-lg px-2 text-sm font-semibold text-accent hover:bg-surface"
          >
            {showAll ? t('agent.less') : t('agent.more', { count: items.length - 1 })}
          </button>
        )}
      </div>
      {done && (
        <p role="status" className="text-sm font-semibold text-accent">
          {done}
        </p>
      )}
      {isPending ? (
        <p role="status" className="text-sm text-fg-muted">
          {t('agent.thinking')}
        </p>
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : items.length === 0 ? (
        <p className="text-sm text-fg-muted">{t('agent.nothing')}</p>
      ) : (
        <div className="grid gap-2 xl:grid-cols-2">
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
