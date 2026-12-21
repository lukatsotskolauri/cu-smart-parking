import type { ComponentType } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { BayesSection } from '../algorithms/BayesSection';
import { CspSection } from '../algorithms/CspSection';
import { HmmSection } from '../algorithms/HmmSection';
import { MinimaxSection } from '../algorithms/MinimaxSection';
import { RulesSection } from '../algorithms/RulesSection';
import { PageShell } from '../components/PageShell';
import { SimulatedData } from '../components/badges';
import { SearchSection } from '../search/SearchSection';

/** `isPersonal`: works with the driver's own request, not with the generated parking data. */
const TOPICS: { id: string; Section: ComponentType; isPersonal?: boolean }[] = [
  { id: 'search', Section: SearchSection },
  { id: 'rules', Section: RulesSection, isPersonal: true },
  { id: 'csp', Section: CspSection },
  { id: 'minimax', Section: MinimaxSection },
  { id: 'bayes', Section: BayesSection },
  { id: 'hmm', Section: HmmSection },
];

export function AlgorithmsPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const { id, Section, isPersonal } =
    TOPICS.find((topic) => topic.id === params.get('topic')) ?? TOPICS[0];
  return (
    <PageShell title={t('nav.algorithms')}>
      <div
        role="group"
        aria-label={t('algorithms.topics')}
        className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6"
      >
        {TOPICS.map((topic) => (
          <button
            key={topic.id}
            type="button"
            aria-pressed={topic.id === id}
            onClick={() => setParams({ topic: topic.id }, { replace: true })}
            className="min-h-11 rounded-lg border border-line bg-surface-raised px-2 text-sm font-semibold hover:border-accent aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-accent-fg"
          >
            {t(`algorithms.${topic.id}`)}
          </button>
        ))}
      </div>
      <div className="grid gap-1">
        <h2 className="text-lg font-bold">{t(`${id}.title`)}</h2>
        <p className="max-w-2xl text-sm text-fg-muted">{t(`${id}.intro`)}</p>
        {!isPersonal && <SimulatedData />}
      </div>
      <Section />
    </PageShell>
  );
}
