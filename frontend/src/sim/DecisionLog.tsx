import { useTranslation } from 'react-i18next';
import type { LogEntry } from '../api/sim';
import { EmptyState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { formatTime } from '../lib/time';
import { useExplain } from '../lib/useExplain';

/** What the algorithms decided, newest first, each with its reason. */
export function DecisionLog({ log }: { log: LogEntry[] }) {
  const { t } = useTranslation();
  const explain = useExplain();
  return (
    <section aria-labelledby="sim-log" className="grid min-h-0 gap-2">
      <h2 id="sim-log" className="font-bold">
        {t('sim.log')}
      </h2>
      {log.length === 0 ? (
        <EmptyState icon="list" text={t('sim.logEmpty')} />
      ) : (
        <ol aria-live="polite" className="grid gap-1.5 text-sm">
          {log.map((entry) => (
            <li key={entry.seq} className="flex gap-2 rounded-lg border border-line px-2.5 py-1.5">
              <time className="shrink-0 text-fg-muted tabular-nums" dateTime={entry.at}>
                {formatTime(new Date(entry.at))}
              </time>
              <p className="min-w-0 break-words">
                {entry.area ? (
                  <AiExplanation area={entry.area} text={entry.text} />
                ) : (
                  <>
                    <span className="mr-1 rounded-md border border-line px-1.5 py-px text-xs font-semibold">
                      {t(entry.kind === 'random' ? 'sim.policies.random' : 'sim.scene')}
                    </span>
                    {explain(entry.text)}
                  </>
                )}
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
