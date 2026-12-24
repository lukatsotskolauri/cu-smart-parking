import { useTranslation } from 'react-i18next';
import type { Explanation } from '../api/client';
import { useExplain } from '../lib/useExplain';
import { Icon } from './Icon';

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
  'relative inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 align-middle text-xs font-semibold whitespace-nowrap';

export function AreaBadge({ area }: { area: AiArea }) {
  const { t } = useTranslation();
  return (
    <span
      data-ai-area={area}
      className={`${BADGE} border-transparent bg-accent-soft text-accent-soft-fg`}
    >
      <Icon name={area} className="size-3.5" />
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

/** A small tag for the demo controls of the admin panel. */
export function DemoTag() {
  const { t } = useTranslation();
  return (
    <span className={`${BADGE} border-line font-normal text-fg-muted`}>{t('common.demo')}</span>
  );
}
