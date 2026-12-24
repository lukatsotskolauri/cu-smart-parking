import { useTranslation } from 'react-i18next';
import type { Proof, ProofStep, Statement } from '../api/client';
import { useExplain } from '../lib/useExplain';
import { Icon } from './Icon';
import { AreaBadge } from './badges';

/** A sentence and the formula it stands for. */
export function StatementText({ statement }: { statement: Statement }) {
  const explain = useExplain();
  return (
    <span className="min-w-0">
      {explain(statement.text)}{' '}
      <code lang="en" className="text-xs break-words text-fg-muted">
        {statement.formula}
      </code>
    </span>
  );
}

/** The rules in the order in which they fired: what each needed and what follows. */
export function ProofSteps({ steps }: { steps: ProofStep[] }) {
  const { t } = useTranslation();
  const explain = useExplain();
  return (
    <ol className="grid gap-3 text-sm">
      {steps.map((step, index) => (
        <li key={step.rule_id} data-rule={step.rule_id} className="flex gap-2">
          <span className="w-5 shrink-0 font-bold tabular-nums">{index + 1}.</span>
          <div className="grid min-w-0 gap-1">
            <p className="font-semibold">{explain(step.explanation)}</p>
            <ul className="grid gap-0.5 text-fg-muted">
              {step.premises.map((premise) => (
                <li key={premise.formula} className="flex gap-2">
                  <Icon name="check" className="mt-0.5 size-4" />
                  <StatementText statement={premise} />
                </li>
              ))}
            </ul>
            <p className="flex gap-2">
              <Icon name="arrow" className="mt-0.5 size-4 text-accent" />
              <span className="sr-only">{t('knowledge.follows')}: </span>
              <StatementText statement={step.conclusion} />
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}

/** Why a booking is denied: from the facts, rule by rule, to the conclusion. */
export function ProofView({ proof }: { proof: Proof }) {
  const { t } = useTranslation();
  return (
    <section
      data-proof
      className="relative grid gap-2 rounded-control border border-line bg-surface p-3 text-sm"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">{t('knowledge.proof')}</h3>
        <AreaBadge area="knowledge" />
      </div>
      <ProofSteps steps={proof.steps} />
    </section>
  );
}
