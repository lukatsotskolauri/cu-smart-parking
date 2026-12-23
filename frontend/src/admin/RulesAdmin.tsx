import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  useChangeKnowledge,
  useChangeSettings,
  useKnowledge,
  useResetSettings,
  useRuleSettings,
  type Knowledge,
  type RuleSetting,
} from '../api/admin';
import { ErrorState, LoadingState } from '../components/States';
import { AreaBadge } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { useExplain } from '../lib/useExplain';
import { Card, INPUT } from './parts';

/** The booking rules of the configuration and of the knowledge base, changed at runtime. */
export function RulesAdmin() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4">
      <Card title={t('admin.rules.settings')}>
        <p className="text-sm text-fg-muted">{t('admin.rules.settingsIntro')}</p>
        <SettingsForm />
      </Card>
      <Card title={t('admin.rules.knowledge')} badge={<AreaBadge area="knowledge" />}>
        <p className="text-sm text-fg-muted">{t('admin.rules.knowledgeIntro')}</p>
        <KnowledgeForm />
      </Card>
    </div>
  );
}

const step = (setting: RuleSetting) =>
  setting.kind === 'money' ? '0.01' : setting.kind === 'share' ? '0.01' : '1';

function SettingsForm() {
  const { t } = useTranslation();
  const settings = useRuleSettings();
  const change = useChangeSettings();
  const reset = useResetSettings();
  const [values, setValues] = useState<Record<string, string>>({});
  // New values from the server replace what was typed.
  const [loaded, setLoaded] = useState<RuleSetting[]>();
  if (settings.data !== loaded) {
    setLoaded(settings.data);
    if (settings.data)
      setValues(Object.fromEntries(settings.data.map((s) => [s.name, String(s.value)])));
  }

  if (settings.error)
    return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />;
  if (!settings.data) return <LoadingState />;
  const changed = settings.data.filter((s) => values[s.name] !== String(s.value));
  const send = () =>
    change.mutate(
      Object.fromEntries(
        changed.map((s) => [s.name, s.kind === 'money' ? values[s.name] : Number(values[s.name])]),
      ),
    );

  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
    >
      <div className="grid gap-2 sm:grid-cols-2">
        {settings.data.map((s) => (
          <label key={s.name} className="grid gap-1 text-sm font-semibold">
            <span>
              {t(`admin.rules.names.${s.name}`)}{' '}
              <span className="font-normal text-fg-muted">
                ({t(`admin.rules.kinds.${s.kind}`)}
                {String(s.value) !== String(s.default) &&
                  `, ${t('admin.rules.default', { value: s.default })}`}
                )
              </span>
            </span>
            <input
              type="number"
              inputMode="decimal"
              min={s.low}
              max={s.high}
              step={step(s)}
              required
              value={values[s.name] ?? ''}
              onChange={(e) => setValues({ ...values, [s.name]: e.target.value })}
              className={`${INPUT} font-normal`}
            />
          </label>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          disabled={changed.length === 0 || change.isPending}
          className={PRIMARY_BUTTON}
        >
          {t('admin.rules.save')}
        </button>
        <button
          type="button"
          disabled={
            reset.isPending || settings.data.every((s) => String(s.value) === String(s.default))
          }
          onClick={() => reset.mutate()}
          className={SECONDARY_BUTTON}
        >
          {t('admin.rules.reset')}
        </button>
      </div>
      {(change.error ?? reset.error) && <ErrorState error={change.error ?? reset.error} />}
    </form>
  );
}

interface Draft {
  parameters: Record<string, string>;
  points: Record<string, string>;
  enabled: Record<string, boolean>;
}

const toDraft = (kb: Knowledge): Draft => ({
  parameters: Object.fromEntries(kb.parameters.map((p) => [p.name, String(p.value)])),
  points: Object.fromEntries(
    kb.rules.filter((r) => r.points !== null).map((r) => [r.id, String(r.points)]),
  ),
  enabled: Object.fromEntries(kb.rules.map((r) => [r.id, r.enabled])),
});

function KnowledgeForm() {
  const { t } = useTranslation();
  const explain = useExplain();
  const kb = useKnowledge();
  const change = useChangeKnowledge();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [loaded, setLoaded] = useState<Knowledge>();
  if (kb.data !== loaded) {
    setLoaded(kb.data);
    if (kb.data) setDraft(toDraft(kb.data));
  }

  if (kb.error) return <ErrorState error={kb.error} onRetry={() => void kb.refetch()} />;
  if (!kb.data || !draft) return <LoadingState />;
  const send = (next: Draft) =>
    change.mutate({
      parameters: Object.fromEntries(
        Object.entries(next.parameters).map(([k, v]) => [k, Number(v)]),
      ),
      points: Object.fromEntries(Object.entries(next.points).map(([k, v]) => [k, Number(v)])),
      disabled: Object.entries(next.enabled)
        .filter(([, on]) => !on)
        .map(([id]) => id),
    });
  const isDirty = JSON.stringify(draft) !== JSON.stringify(toDraft(kb.data));
  const isDefault =
    kb.data.rules.every((r) => r.enabled && r.points === r.default_points) &&
    kb.data.parameters.every((p) => p.value === p.default);

  return (
    <form
      className="grid gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        send(draft);
      }}
    >
      <div className="grid gap-2 sm:grid-cols-2">
        {kb.data.parameters.map((p) => (
          <label key={p.name} className="grid gap-1 text-sm font-semibold">
            <span>
              {t(`admin.rules.parameters.${p.name}`)}{' '}
              {p.value !== p.default && (
                <span className="font-normal text-fg-muted">
                  ({t('admin.rules.default', { value: p.default })})
                </span>
              )}
            </span>
            <input
              type="number"
              min={p.low}
              max={p.high}
              required
              value={draft.parameters[p.name] ?? ''}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  parameters: { ...draft.parameters, [p.name]: e.target.value },
                })
              }
              className={`${INPUT} font-normal`}
            />
          </label>
        ))}
      </div>
      <ul className="grid gap-2">
        {kb.data.rules.map((rule) => (
          <li
            key={rule.id}
            className={`grid gap-1.5 rounded-lg border border-line p-2.5 ${draft.enabled[rule.id] ? '' : 'opacity-70'}`}
          >
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex min-h-11 items-center gap-2 font-semibold">
                <input
                  type="checkbox"
                  checked={draft.enabled[rule.id]}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      enabled: { ...draft.enabled, [rule.id]: e.target.checked },
                    })
                  }
                  className="size-5 accent-accent"
                />
                <code className="text-sm">{rule.id}</code>
              </label>
              <span className="text-xs text-fg-muted">{t(`admin.rules.topics.${rule.topic}`)}</span>
              {rule.points !== null && (
                <label className="ml-auto flex items-center gap-2 text-sm font-semibold">
                  {t('admin.rules.points')}
                  <input
                    type="number"
                    min={0}
                    max={50}
                    required
                    value={draft.points[rule.id] ?? ''}
                    onChange={(e) =>
                      setDraft({ ...draft, points: { ...draft.points, [rule.id]: e.target.value } })
                    }
                    className="min-h-11 w-20 rounded-lg border border-line bg-surface px-2 font-normal"
                  />
                </label>
              )}
            </div>
            <p className="text-sm">{explain(rule.text)}</p>
            <p className="font-mono text-xs break-words text-fg-muted">{rule.formula}</p>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={!isDirty || change.isPending} className={PRIMARY_BUTTON}>
          {t('admin.rules.save')}
        </button>
        <button
          type="button"
          disabled={isDefault || change.isPending}
          onClick={() => change.mutate({ parameters: {}, points: {}, disabled: [] })}
          className={SECONDARY_BUTTON}
        >
          {t('admin.rules.resetKnowledge')}
        </button>
      </div>
      {change.error && <ErrorState error={change.error} />}
    </form>
  );
}
