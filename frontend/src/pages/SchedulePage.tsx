import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import type { Recommendation } from '../api/agent';
import { useIsMockData, useVirtualClock } from '../api/health';
import {
  useDeleteLecture,
  useLectures,
  useLoadTimetable,
  useSaveLecture,
  useSimulateCancellation,
  useUpcoming,
  type Lecture,
  type LectureDay,
  type LectureInput,
} from '../api/schedule';
import { AgentRecommendation } from '../components/AgentRecommendation';
import { Icon } from '../components/Icon';
import { PageShell } from '../components/PageShell';
import { EmptyState, ErrorState, LoadingState, LoginNeeded } from '../components/States';
import { StatusChip } from '../components/StatusChip';
import { SuccessCheck } from '../components/SuccessCheck';
import { SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON, SMALL_BUTTON } from '../components/buttons';
import { formatDay, formatTime } from '../lib/time';
import { useSessionStore } from '../stores/session';

/** Monday first, as the timetable counts; the date names count from Sunday. */
const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6];
const dayName = (weekday: number) => `date.weekdays.${(weekday + 1) % 7}`;
const hhmm = (time: string) => time.slice(0, 5);
/** In the order of the first item of each group. */
function groupBy<T, K>(items: T[], key: (item: T) => K): Map<K, T[]> {
  const groups = new Map<K, T[]>();
  for (const item of items) groups.set(key(item), [...(groups.get(key(item)) ?? []), item]);
  return groups;
}

const SECTION = 'grid gap-3 card p-3 sm:p-4';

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
  const lectures = useLectures();
  const upcoming = useUpcoming();
  if (lectures.error)
    return <ErrorState error={lectures.error} onRetry={() => lectures.refetch()} />;
  if (!lectures.data) return <LoadingState shape="cards" />;
  if (lectures.data.length === 0) {
    return (
      <EmptyState art="calendar" text={t('schedule.empty')}>
        <div className="flex flex-wrap justify-center gap-2">
          <LoadTimetable />
        </div>
        <LectureEditor />
      </EmptyState>
    );
  }
  return (
    <>
      <p className="text-sm text-fg-muted">{t('schedule.intro')}</p>
      {upcoming.error && (
        <ErrorState error={upcoming.error} onRetry={() => void upcoming.refetch()} />
      )}
      {upcoming.isPending ? (
        <LoadingState shape="cards" />
      ) : (
        upcoming.data && (
          <>
            <Suggestions items={upcoming.data.suggestions} />
            <ComingUp days={upcoming.data.days} />
          </>
        )
      )}
      <Weekly lectures={lectures.data} />
    </>
  );
}

// --- suggestions ---

function Suggestions({ items }: { items: Recommendation[] }) {
  const { t } = useTranslation();
  const [showAll, setShowAll] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const shown = showAll ? items : items.slice(0, 3);
  return (
    <section aria-labelledby="suggestions" className={SECTION}>
      <h2 id="suggestions" className="flex items-center gap-2 text-section font-bold">
        <Icon name="assistant" className="size-5 text-accent" />
        {t('schedule.suggestions')}
      </h2>
      <p className="text-sm text-fg-muted">{t('schedule.suggestionsHint')}</p>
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
      {items.length > 3 && (
        <button
          type="button"
          aria-expanded={showAll}
          onClick={() => setShowAll(!showAll)}
          className={`${SECONDARY_BUTTON} sm:justify-self-start`}
        >
          {showAll ? t('agent.less') : t('agent.more', { count: items.length - 3 })}
        </button>
      )}
    </section>
  );
}

// --- the next days ---

function ComingUp({ days }: { days: LectureDay[] }) {
  const { t } = useTranslation();
  const byDay = groupBy(days, (d) => d.day);
  return (
    <section aria-labelledby="coming-up" className={SECTION}>
      <h2 id="coming-up" className="text-section font-bold">
        {t('schedule.comingUp')}
      </h2>
      {days.length === 0 ? (
        <p className="text-sm text-fg-muted">{t('schedule.noneComing')}</p>
      ) : (
        <ul className="grid gap-3">
          {[...byDay].map(([day, lectures]) => (
            <li key={day}>
              <h3 className="text-sm font-bold text-fg-muted">
                {formatDay(t, new Date(lectures[0].start))}
              </h3>
              <ul className="mt-1 grid gap-1">
                {lectures.map((d) => (
                  <ComingLecture key={`${d.lecture_id}-${d.day}`} day={d} />
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ComingLecture({ day }: { day: LectureDay }) {
  const { t } = useTranslation();
  const { devMode } = useVirtualClock();
  const isMock = useIsMockData();
  const simulate = useSimulateCancellation();
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-control bg-surface px-3 py-2 text-sm">
      <span className="font-semibold tabular-nums">
        {formatTime(new Date(day.start))}–{formatTime(new Date(day.end))}
      </span>
      <span className={`min-w-0 flex-1 ${day.cancelled ? 'text-fg-muted line-through' : ''}`}>
        {day.title}
      </span>
      {day.cancelled && <StatusChip status="occupied">{t('schedule.cancelled')}</StatusChip>}
      {day.booking && (
        <StatusChip status="booked">
          {t('schedule.booked', { spot: day.booking.spot_code })}
        </StatusChip>
      )}
      {devMode && isMock && (
        <span className="flex items-center gap-1.5">
          <SimulatedBadge />
          <button
            type="button"
            disabled={simulate.isPending}
            onClick={() =>
              simulate.mutate({
                lectureId: day.lecture_id,
                day: day.day,
                cancelled: !day.cancelled,
              })
            }
            className={`${SMALL_BUTTON} text-xs!`}
          >
            {t(day.cancelled ? 'schedule.restore' : 'schedule.simulateCancel')}
          </button>
        </span>
      )}
      {simulate.error && <ErrorState error={simulate.error} />}
    </li>
  );
}

// --- the weekly lectures ---

function Weekly({ lectures }: { lectures: Lecture[] }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState<Lecture | 'new' | null>(null);
  const remove = useDeleteLecture();
  const byWeekday = groupBy(lectures, (l) => l.weekday);
  return (
    <section aria-labelledby="weekly" className={SECTION}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="weekly" className="text-section font-bold">
          {t('schedule.weekly')}
        </h2>
        <div className="flex flex-wrap gap-2">
          <LoadTimetable confirm />
          <button type="button" onClick={() => setEditing('new')} className={SECONDARY_BUTTON}>
            <Icon name="plus" />
            {t('schedule.add')}
          </button>
        </div>
      </div>
      {editing && (
        <LectureEditor
          lecture={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
      {remove.error && <ErrorState error={remove.error} />}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {WEEKDAYS.filter((w) => byWeekday.has(w)).map((w) => (
          <li key={w}>
            <h3 className="text-sm font-bold text-fg-muted">{t(dayName(w))}</h3>
            <ul className="mt-1 grid gap-1">
              {byWeekday.get(w)!.map((lecture) => (
                <li
                  key={lecture.id}
                  className="flex items-center gap-2 rounded-control bg-surface py-1 pr-1 pl-3 text-sm"
                >
                  <span className="font-semibold tabular-nums">
                    {hhmm(lecture.start_time)}–{hhmm(lecture.end_time)}
                  </span>
                  <span className="min-w-0 flex-1 break-words">{lecture.title}</span>
                  <button
                    type="button"
                    aria-label={t('schedule.edit', { title: lecture.title })}
                    onClick={() => setEditing(lecture)}
                    className="grid size-11 place-items-center rounded-control text-fg-muted hover:bg-surface-raised hover:text-fg"
                  >
                    <Icon name="edit" className="size-4" />
                  </button>
                  <button
                    type="button"
                    aria-label={t('schedule.delete', { title: lecture.title })}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(lecture.id)}
                    className="grid size-11 place-items-center rounded-control text-fg-muted hover:bg-surface-raised hover:text-danger"
                  >
                    <Icon name="trash" className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Replaces the schedule with the university's (in the mock phase: the generated one). */
function LoadTimetable({ confirm = false }: { confirm?: boolean }) {
  const { t } = useTranslation();
  const isMock = useIsMockData();
  const load = useLoadTimetable();
  return (
    <div className="grid gap-1">
      <button
        type="button"
        disabled={load.isPending}
        onClick={() => {
          if (!confirm || window.confirm(t('schedule.replaceConfirm'))) load.mutate();
        }}
        className={confirm ? SECONDARY_BUTTON : PRIMARY_BUTTON}
      >
        {t('schedule.load')}
        {isMock && <SimulatedBadge />}
      </button>
      {load.error && <ErrorState error={load.error} />}
    </div>
  );
}

function LectureEditor({ lecture, onClose }: { lecture?: Lecture; onClose?: () => void }) {
  const { t } = useTranslation();
  const save = useSaveLecture();
  const [form, setForm] = useState<LectureInput>(() => ({
    weekday: lecture?.weekday ?? 0,
    start_time: hhmm(lecture?.start_time ?? '09:00'),
    end_time: hhmm(lecture?.end_time ?? '10:20'),
    title: lecture?.title ?? '',
  }));
  const problem = !form.title.trim()
    ? 'schedule.needTitle'
    : form.end_time <= form.start_time
      ? 'schedule.endAfterStart'
      : null;
  const [isTouched, setTouched] = useState(false);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (problem) return;
    save.mutate(
      { ...form, title: form.title.trim(), id: lecture?.id },
      { onSuccess: () => (onClose ? onClose() : setForm({ ...form, title: '' })) },
    );
  };
  const field = 'grid gap-1 text-sm font-semibold';
  const input = 'min-h-11 rounded-control border border-line bg-surface px-3 font-normal text-fg';

  return (
    <form
      onSubmit={submit}
      aria-label={t(lecture ? 'schedule.editTitle' : 'schedule.addTitle')}
      className="grid w-full max-w-xl gap-3 rounded-control border border-line bg-surface p-3 text-left sm:grid-cols-2"
    >
      <label className={`${field} sm:col-span-2`}>
        {t('schedule.title')}
        <input
          value={form.title}
          maxLength={100}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
          className={input}
        />
      </label>
      <label className={`${field} sm:col-span-2`}>
        {t('schedule.weekday')}
        <select
          value={form.weekday}
          onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}
          className={input}
        >
          {WEEKDAYS.map((w) => (
            <option key={w} value={w}>
              {t(dayName(w))}
            </option>
          ))}
        </select>
      </label>
      <label className={field}>
        {t('schedule.start')}
        <input
          type="time"
          required
          value={form.start_time}
          onChange={(e) => setForm({ ...form, start_time: e.target.value })}
          className={input}
        />
      </label>
      <label className={field}>
        {t('schedule.end')}
        <input
          type="time"
          required
          value={form.end_time}
          onChange={(e) => setForm({ ...form, end_time: e.target.value })}
          className={input}
        />
      </label>
      {isTouched && problem && (
        <p role="alert" className="text-sm font-semibold text-danger sm:col-span-2">
          {t(problem)}
        </p>
      )}
      {save.error && (
        <div className="sm:col-span-2">
          <ErrorState error={save.error} />
        </div>
      )}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <button type="submit" disabled={save.isPending} className={PRIMARY_BUTTON}>
          {t(lecture ? 'schedule.save' : 'schedule.add')}
        </button>
        {onClose && (
          <button type="button" onClick={onClose} className={SECONDARY_BUTTON}>
            {t('schedule.cancel')}
          </button>
        )}
      </div>
    </form>
  );
}
