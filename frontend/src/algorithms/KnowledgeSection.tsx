import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useCanBook, useKnownRules, type CanBookQuestion } from '../api/ai';
import { useDevUsers } from '../api/auth';
import { useVirtualClock } from '../api/health';
import { useAllSpots, useZones, type SpotType } from '../api/parking';
import { ProofSteps, StatementText } from '../components/ProofView';
import { ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { AiExplanation, AreaBadge } from '../components/badges';
import { useSessionStore, type User } from '../stores/session';
import { KnownRules } from './KnownRules';
import { Select } from './Select';
import { TrustLab } from './TrustLab';
import { CARD } from './fields';

const SPOT_TYPES: SpotType[] = ['regular', 'vip', 'ev', 'staff', 'disabled'];
const HOURS_AHEAD = [0, 0.5, 1.5, 2, 4, 24];

export function KnowledgeSection() {
  const { t } = useTranslation();
  const user = useSessionStore((s) => s.user);
  if (!user) {
    return <LoginNeeded from="/algorithms?topic=knowledge" text={t('knowledge.loginNeeded')} />;
  }
  return <KnowledgeLab key={user.id} me={user} />;
}

function KnowledgeLab({ me }: { me: User }) {
  const { t } = useTranslation();
  const { getNow, devMode } = useVirtualClock();
  const users = useDevUsers(null, '', devMode).data ?? [];
  const zones = useZones(true);
  const { zoneSpots, error: spotsError, refetch: refetchSpots } = useAllSpots(zones.data, true);
  const rules = useKnownRules();
  const [userId, setUserId] = useState(me.id);
  const [zoneId, setZoneId] = useState<number | null>(null);
  const [spotId, setSpotId] = useState<number | null>(null);
  const [hoursAhead, setHoursAhead] = useState(0);
  const [spotType, setSpotType] = useState<SpotType | null>(null);
  const [isMember, setIsMember] = useState<boolean | null>(null);

  const zone = zoneSpots.find((z) => z.zone_id === (zoneId ?? zones.data?.[0]?.id));
  const spots = zone?.spots ?? [];
  const spot = spots.find((s) => s.id === spotId) ?? spots[0];
  const question = spot && {
    user_id: userId,
    spot_id: spot.id,
    spot_type: spotType,
    is_vip_member: isMember,
  };

  const loadError = zones.error ?? spotsError ?? rules.error;
  if (loadError) {
    const retry = () => {
      void zones.refetch();
      void rules.refetch();
      refetchSpots();
    };
    return <ErrorState error={loadError} onRetry={retry} />;
  }
  if (!question || !zone || !zones.data || !rules.data) return <LoadingState />;

  const label = (user: User) =>
    `${user.full_name} · ${t(`auth.roles.${user.role}`)} · ${user.trust_score}`;
  const asIs = { value: null, label: t('knowledge.asIs') };
  return (
    <>
      <section className={CARD}>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select
            label={t('knowledge.user')}
            value={userId}
            options={[me, ...users.filter((u) => u.id !== me.id)].map((user) => ({
              value: user.id,
              label: label(user),
            }))}
            onChange={setUserId}
          />
          <Select
            label={t('spot.zone')}
            value={zone.zone_id}
            options={zones.data.map(({ id, code }) => ({
              value: id,
              label: t('map.zone', { code }),
            }))}
            onChange={setZoneId}
          />
          <Select
            label={t('knowledge.spot')}
            value={spot.id}
            options={spots.map((s) => ({
              value: s.id,
              label: `${s.code} · ${t(`spot.types.${s.type}`)}`,
            }))}
            onChange={setSpotId}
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
          <Select<SpotType | null>
            label={t('knowledge.whatIfType')}
            value={spotType}
            options={[
              asIs,
              ...SPOT_TYPES.map((type) => ({ value: type, label: t(`spot.types.${type}`) })),
            ]}
            onChange={setSpotType}
          />
          <Select<boolean | null>
            label={t('knowledge.whatIfMember')}
            value={isMember}
            options={[
              asIs,
              { value: true, label: t('knowledge.yes') },
              { value: false, label: t('knowledge.no') },
            ]}
            onChange={setIsMember}
          />
        </div>
      </section>
      <Answer question={question} hoursAhead={hoursAhead} getNow={getNow} />
      <TrustLab />
      <KnownRules data={rules.data} />
    </>
  );
}

interface AnswerProps {
  question: CanBookQuestion;
  hoursAhead: number;
  getNow: () => Date;
}

function Answer({ question, hoursAhead, getNow }: AnswerProps) {
  const { t } = useTranslation();
  const { data, error, refetch, isPlaceholderData } = useCanBook(question, hoursAhead, getNow);
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <LoadingState />;
  const { allowed, explanation, proof } = data.decision;
  const check = data.model_check;
  const badge = allowed
    ? 'bg-status-free text-status-free-fg'
    : 'bg-status-occupied text-status-occupied-fg';
  return (
    <div
      className={`grid items-start gap-4 lg:grid-cols-2 ${isPlaceholderData ? 'opacity-60' : ''}`}
    >
      <section className={CARD}>
        <h2 className="text-lg font-bold">{t('knowledge.facts')}</h2>
        <ul data-facts className="grid gap-1.5 text-sm">
          {data.facts.map((fact) => (
            <li key={fact.formula}>
              <StatementText statement={fact} />
            </li>
          ))}
        </ul>
      </section>
      <section className={CARD}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-lg font-bold">{t('knowledge.fired')}</h2>
          <AreaBadge area="knowledge" />
        </div>
        {data.fired.length > 0 ? (
          <ProofSteps steps={data.fired} />
        ) : (
          <p className="text-sm text-fg-muted">{t('knowledge.noneFired')}</p>
        )}
        {allowed && (
          <div className="grid gap-1.5 text-sm">
            <h3 className="font-semibold">{t('knowledge.whyNot')}</h3>
            <ul className="grid gap-1 text-fg-muted">
              {proof.not_fired.map(({ rule_id, because }) => (
                <li key={rule_id} className="flex gap-2">
                  <span aria-hidden="true">✓</span>
                  <StatementText statement={because} />
                </li>
              ))}
            </ul>
          </div>
        )}
        <div
          role="status"
          data-allowed={allowed}
          className="grid justify-items-start gap-2 border-t border-line pt-4 text-sm"
        >
          <h3 className="font-semibold">{t('knowledge.conclusion')}</h3>
          <span className={`rounded-md px-2.5 py-1 font-bold ${badge}`}>
            {t(allowed ? 'knowledge.allowed' : 'knowledge.denied')}
          </span>
          <p>
            <AiExplanation area="knowledge" text={explanation} />
          </p>
          {allowed && !data.spot_is_free && (
            <p className="font-semibold">{t('knowledge.notFree')}</p>
          )}
        </div>
        <p data-agrees={check.agrees} className="text-xs text-fg-muted">
          {t(check.agrees ? 'knowledge.modelCheck' : 'knowledge.modelCheckDiffers', {
            propositions: check.propositions,
            worlds: 2 ** check.propositions,
            visited: check.visited,
            models: check.models,
          })}
        </p>
      </section>
    </div>
  );
}
