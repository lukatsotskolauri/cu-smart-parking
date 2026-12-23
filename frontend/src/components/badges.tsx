import { useTranslation } from 'react-i18next';
import type { Explanation } from '../api/client';
import { useIsMockData } from '../api/health';
import { useExplain } from '../lib/useExplain';

/** The 7 areas of the course. Every AI feature belongs to exactly one. */
export type AiArea =
  | 'search'
  | 'knowledge'
  | 'uncertainty'
  | 'optimization'
  | 'machine_learning'
  | 'neural_networks'
  | 'nlp';

const BADGE =
  'relative inline-block shrink-0 rounded-md border px-1.5 py-px text-xs font-semibold whitespace-nowrap';

export function AreaBadge({ area }: { area: AiArea }) {
  const { t } = useTranslation();
  return (
    <span data-ai-area={area} className={`${BADGE} border-accent text-accent`}>
      <span className="sr-only">{t('aiAreas.label')}: </span>
      {t(`aiAreas.${area}`)}
    </span>
  );
}

/** The reason for a decision, with the AI area it comes from. */
export function AiExplanation({ area, text }: { area: AiArea; text: Explanation }) {
  const explain = useExplain();
  return (
    <>
      <AreaBadge area={area} /> {explain(text)}
    </>
  );
}

/** Marks everything that is not real. Features that really work have no badge. */
export function SimulatedBadge() {
  const { t } = useTranslation();
  return (
    <span data-simulated className={`${BADGE} border-dashed border-fg-muted text-fg`}>
      {t('simulated.badge')}
    </span>
  );
}

/** Says that the parking data on this page is generated; nothing once real sensors are connected. */
export function SimulatedData() {
  const { t } = useTranslation();
  if (!useIsMockData()) return null;
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-fg-muted">
      <SimulatedBadge /> {t('simulated.data')}
    </p>
  );
}
