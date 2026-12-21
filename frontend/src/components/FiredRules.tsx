import { useTranslation } from 'react-i18next';
import type { Decision } from '../api/client';
import { useExplain } from '../lib/useExplain';

/** The rules that forbid a booking. */
export function FiredRules({ decision }: { decision: Decision }) {
  const { t } = useTranslation();
  const explain = useExplain();
  return (
    <section className="grid gap-1 rounded-lg border border-line bg-surface p-3 text-sm">
      <h3 className="font-semibold">{t('rules.firedTitle')}</h3>
      <ul className="grid list-disc gap-1 pl-5">
        {decision.rules
          .filter((rule) => rule.fired)
          .map((rule) => (
            <li key={rule.id}>{explain(rule.explanation)}</li>
          ))}
      </ul>
    </section>
  );
}
