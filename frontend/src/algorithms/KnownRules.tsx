import { useTranslation } from 'react-i18next';
import type { KnownRulesData } from '../api/ai';
import { useExplain } from '../lib/useExplain';
import { CARD } from './fields';

/** Everything the knowledge base knows, as logical implications. */
export function KnownRules({ data }: { data: KnownRulesData }) {
  const { t } = useTranslation();
  const explain = useExplain();
  return (
    <section className={CARD}>
      <h2 className="text-lg font-bold">{t('knowledge.rules')}</h2>
      <ul className="grid gap-3 text-sm">
        {data.rules.map((rule) => (
          <li key={rule.id} className="grid gap-0.5">
            <span>{explain(rule.text)}</span>
            <code lang="en" className="text-xs break-words text-fg-muted">
              {rule.formula}
            </code>
          </li>
        ))}
      </ul>
      <p className="text-xs break-words text-fg-muted">
        {t('knowledge.parameters')}{' '}
        <code lang="en">
          {Object.entries(data.parameters)
            .map(([name, value]) => `${name} = ${value}`)
            .join(', ')}
        </code>
      </p>
    </section>
  );
}
