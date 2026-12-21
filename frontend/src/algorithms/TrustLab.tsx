import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useTrustProof, type TrustQuestion } from '../api/ai';
import { ProofSteps } from '../components/ProofView';
import { ErrorState, LoadingState } from '../components/States';
import { AreaBadge } from '../components/badges';
import { Select } from './Select';
import { CARD } from './fields';

/** `minutes` counts from the start of the booking. */
const CASES: (TrustQuestion & { key: string })[] = [
  { key: 'noShow', event: 'no_show', minutes: 15 },
  { key: 'onTime', event: 'enter', minutes: 5 },
  { key: 'late', event: 'enter', minutes: 25 },
  { key: 'earlyCancel', event: 'cancel', minutes: -60 },
  { key: 'lateCancel', event: 'cancel', minutes: -10 },
];

/** What a behaviour would do to the trust score of the driver, and why. */
export function TrustLab() {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState(CASES[0]);
  const { data, error, refetch } = useTrustProof(chosen);
  return (
    <section className={CARD}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">{t('knowledge.trustTitle')}</h2>
        <AreaBadge area="knowledge" />
      </div>
      <Select
        label={t('knowledge.behaviour')}
        value={chosen}
        options={CASES.map((c) => ({ value: c, label: t(`knowledge.cases.${c.key}`) }))}
        onChange={setChosen}
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !data ? (
        <LoadingState />
      ) : (
        <>
          {data.proofs.length > 0 ? (
            data.proofs.map((proof) => (
              <ProofSteps key={proof.conclusion.formula} steps={proof.steps} />
            ))
          ) : (
            <p className="text-sm text-fg-muted">{t('knowledge.noTrustRule')}</p>
          )}
          <p role="status" className="font-semibold tabular-nums">
            {t('knowledge.score', { before: data.before, after: data.after })}
          </p>
        </>
      )}
      <p className="text-xs text-fg-muted">{t('knowledge.trustHint')}</p>
    </section>
  );
}
