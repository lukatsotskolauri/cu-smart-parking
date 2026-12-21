import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useRuleEvaluation } from '../api/ai';
import type { RuleResult } from '../api/client';
import { useVirtualClock } from '../api/health';
import type { SpotType } from '../api/parking';
import { ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { AiExplanation, AreaBadge } from '../components/badges';
import { useExplain } from '../lib/useExplain';
import { useSessionStore, type User } from '../stores/session';
import { Select } from './Select';
import { CARD } from './fields';

const SPOT_TYPES: SpotType[] = ['regular', 'ev', 'staff', 'disabled'];
const HOURS_AHEAD = [0, 0.5, 1.5, 2, 4, 24];

export function RulesSection() {
  const { t } = useTranslation();
  const user = useSessionStore((s) => s.user);
  const { now, getNow } = useVirtualClock();
  if (!user) return <LoginNeeded from="/algorithms?topic=rules" text={t('rules.loginNeeded')} />;
  if (!now) return <LoadingState />;
  return <Evaluation key={user.id} user={user} getNow={getNow} />;
}

function Evaluation({ user, getNow }: { user: User; getNow: () => Date }) {
  const { t } = useTranslation();
  const explain = useExplain();
  const [spotType, setSpotType] = useState<SpotType>('regular');
  const [hoursAhead, setHoursAhead] = useState(0);
  const { data, error, refetch } = useRuleEvaluation(spotType, hoursAhead, getNow);

  const outcome = () => {
    if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
    if (!data) return <LoadingState />;
    const { allowed, explanation, rules } = data.decision;
    const badge = allowed
      ? 'bg-status-free text-status-free-fg'
      : 'bg-status-occupied text-status-occupied-fg';
    return (
      <>
        <p className="text-sm">
          <strong>{user.full_name}</strong> · {t(`auth.roles.${user.role}`)} ·{' '}
          {t('rules.trust', { score: data.trust_score })}
        </p>
        <div role="status" className="grid justify-items-start gap-2 text-sm">
          <span className={`rounded-md px-2.5 py-1 font-bold ${badge}`}>
            {t(allowed ? 'rules.allowed' : 'rules.denied')}
          </span>
          <p>
            <AiExplanation area="knowledge" text={explanation} />
          </p>
        </div>
        <ul className="grid gap-2 lg:grid-cols-2">
          {rules.map((rule) => (
            <RuleCard key={rule.id} rule={rule} />
          ))}
        </ul>
      </>
    );
  };

  return (
    <>
      <section className={CARD}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select
            label={t('spot.type')}
            value={spotType}
            options={SPOT_TYPES.map((type) => ({ value: type, label: t(`spot.types.${type}`) }))}
            onChange={setSpotType}
          />
          <Select
            label={t('algorithms.start')}
            value={hoursAhead}
            options={HOURS_AHEAD.map((hours) => ({
              value: hours,
              label: hours ? t('algorithms.inHours', { hours }) : t('algorithms.now'),
            }))}
            onChange={setHoursAhead}
          />
        </div>
        {outcome()}
      </section>
      {data && !error && (
        <section className={CARD}>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold">{t('rules.trustTitle')}</h2>
            <AreaBadge area="knowledge" />
          </div>
          <ul className="grid gap-2 text-sm">
            {data.trust_rules.map(({ id, points, text }) => (
              <li key={id} className="flex gap-3">
                <span
                  className={`w-9 shrink-0 text-right font-bold tabular-nums ${points < 0 ? 'text-danger' : ''}`}
                >
                  {points > 0 ? `+${points}` : points}
                </span>
                {explain(text)}
              </li>
            ))}
          </ul>
          <p className="text-xs text-fg-muted">{t('rules.trustHint')}</p>
        </section>
      )}
    </>
  );
}

/** IF all these conditions hold THEN the booking is denied. */
function RuleCard({ rule }: { rule: RuleResult }) {
  const { t } = useTranslation();
  const explain = useExplain();
  return (
    <li
      data-rule={rule.id}
      className={`grid content-start gap-2 rounded-lg border p-3 text-sm ${rule.fired ? 'border-danger' : 'border-line'}`}
    >
      <p className="flex items-start justify-between gap-3">
        <span className="font-semibold">{explain(rule.explanation)}</span>
        <span className={`shrink-0 font-bold ${rule.fired ? 'text-danger' : 'text-fg-muted'}`}>
          {t(rule.fired ? 'rules.fired' : 'rules.notFired')}
        </span>
      </p>
      <ul className="grid gap-1 text-fg-muted">
        {rule.conditions.map((condition, index) => (
          <li key={index} className="flex gap-2">
            <span aria-hidden="true" className="w-4 shrink-0 text-center font-bold">
              {condition.holds ? '✓' : '✗'}
            </span>
            <span className="relative">
              <span className="sr-only">
                {t(condition.holds ? 'rules.holds' : 'rules.holdsNot')}:{' '}
              </span>
              {explain(condition.text)}
            </span>
          </li>
        ))}
      </ul>
    </li>
  );
}
