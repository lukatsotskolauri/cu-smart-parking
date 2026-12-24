import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Recommendation } from '../api/agent';
import { useVirtualClock } from '../api/health';
import {
  useLectures,
  useLoadTimetable,
  useUpcoming,
  type Lecture,
  type LectureDay,
} from '../api/schedule';
import { AgentRecommendation } from '../components/AgentRecommendation';
import { Icon } from '../components/Icon';
import { PageShell } from '../components/PageShell';
import { EmptyState, ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { SuccessCheck } from '../components/SuccessCheck';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { weekdayOf } from '../lib/time';
import { LectureDialog } from '../schedule/LectureDialog';
import { WeekView } from '../schedule/WeekView';
import { useSessionStore } from '../stores/session';

export function SchedulePage() {
  const { t } = useTranslation();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return (
    <PageShell title={t('nav.schedule')}>
      {isLoggedIn ? (
        <Schedule />
      ) : (
        <LoginNeeded from="/schedule" text={t('schedule.loginNeeded')} />
      )}
    </PageShell>
  );
}

function Schedule() {
  const { t } = useTranslation();
  const { now } = useVirtualClock();
  const lectures = useLectures();
  const upcoming = useUpcoming();
  const [editing, setEditing] = useState<Lecture | 'new' | null>(null);
  if (lectures.error)
    return <ErrorState error={lectures.error} onRetry={() => lectures.refetch()} />;
  if (!lectures.data) return <LoadingState shape="cards" />;

  const today = now && weekdayOf(now);
  // The days come in order, so the first one of a lecture is its next.
  const next = new Map<number, LectureDay>();
  for (const day of upcoming.data?.days ?? [])
    if (!next.has(day.lecture_id)) next.set(day.lecture_id, day);
  const add = (
    <button type="button" onClick={() => setEditing('new')} className={PRIMARY_BUTTON}>
      <Icon name="plus" />
      {t('schedule.add')}
    </button>
  );

  return (
    <>
      {lectures.data.length === 0 ? (
        <EmptyState art="calendar" text={t('schedule.empty')}>
          <div className="flex flex-wrap justify-center gap-2">
            {add}
            <LoadTimetable />
          </div>
        </EmptyState>
      ) : (
        <>
          <section aria-label={t('nav.schedule')} className="card grid gap-4 p-3 sm:p-5">
            <div className="flex flex-wrap-reverse justify-end gap-2 whitespace-nowrap max-sm:*:flex-1">
              <LoadTimetable confirm />
              {add}
            </div>
            <WeekView lectures={lectures.data} next={next} today={today} onOpen={setEditing} />
          </section>
          {upcoming.error && (
            <ErrorState error={upcoming.error} onRetry={() => void upcoming.refetch()} />
          )}
          {upcoming.isPending ? (
            <LoadingState shape="cards" />
          ) : (
            upcoming.data && <Suggestions items={upcoming.data.suggestions} />
          )}
        </>
      )}
      {editing && (
        <LectureDialog
          lecture={editing === 'new' ? undefined : editing}
          next={editing === 'new' ? undefined : next.get(editing.id)}
          weekday={today}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}

function Suggestions({ items }: { items: Recommendation[] }) {
  const { t } = useTranslation();
  const [showAll, setShowAll] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const shown = showAll ? items : items.slice(0, 2);
  return (
    <section aria-labelledby="suggestions" className="grid gap-3 card p-3 sm:p-5">
      <h2 id="suggestions" className="flex items-center gap-2 text-section font-bold">
        <Icon name="assistant" className="size-5 text-accent" />
        {t('schedule.suggestions')}
      </h2>
      {done && (
        <p role="status" className="flex items-center gap-2 text-sm font-semibold">
          <SuccessCheck className="size-6" />
          {done}
        </p>
      )}
      {items.length === 0 ? (
        <p className="text-sm">{t('schedule.allBooked')}</p>
      ) : (
        <div className="stagger grid gap-2 md:grid-cols-2">
          {shown.map((item) => (
            <AgentRecommendation key={item.start} item={item} onDone={setDone} />
          ))}
        </div>
      )}
      {items.length > 2 && (
        <button
          type="button"
          aria-expanded={showAll}
          onClick={() => setShowAll(!showAll)}
          className={`${SECONDARY_BUTTON} sm:justify-self-start`}
        >
          {showAll ? t('agent.less') : t('agent.more', { count: items.length - 2 })}
        </button>
      )}
    </section>
  );
}

/** Replaces the schedule with the university's (in the mock phase: the generated one). */
function LoadTimetable({ confirm = false }: { confirm?: boolean }) {
  const { t } = useTranslation();
  const load = useLoadTimetable();
  return (
    <div className="grid gap-1">
      <button
        type="button"
        disabled={load.isPending}
        onClick={() => {
          if (!confirm || window.confirm(t('schedule.replaceConfirm'))) load.mutate();
        }}
        className={SECONDARY_BUTTON}
      >
        {t('schedule.load')}
      </button>
      {load.error && <ErrorState error={load.error} />}
    </div>
  );
}
