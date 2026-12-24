import { useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import type { Lecture, LectureDay } from '../api/schedule';
import { Icon } from '../components/Icon';
import { WEEKDAYS, dayName, hhmm, hoursOf, minutesOf, placeDay } from './week';

/** The height of an hour, in rem. */
const HOUR = 4;
/** Solid, so the lines of the grid do not show through. */
const COLORS = [
  'border-series-1 bg-lecture-1',
  'border-series-2 bg-lecture-2',
  'border-series-3 bg-lecture-3',
];

interface Props {
  lectures: Lecture[];
  /** The next time of each lecture, by its id: cancelled, booked or neither. */
  next: ReadonlyMap<number, LectureDay>;
  /** 0 = Monday; undefined until the clock is known. */
  today: number | undefined;
  onOpen: (lecture: Lecture) => void;
}

/** The week as a grid on laptops, and one day at a time on smaller screens. */
export function WeekView({ lectures, next, today, onOpen }: Props) {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<number | null>(null);
  const day = chosen ?? today ?? 0;
  const of = (weekday: number) => lectures.filter((l) => l.weekday === weekday);
  // A subject keeps its color through the week.
  const titles = [...new Set(lectures.map((l) => l.title))].sort();
  const block = (lecture: Lecture, style?: CSSProperties) => (
    <LectureBlock
      key={lecture.id}
      lecture={lecture}
      next={next.get(lecture.id)}
      color={COLORS[titles.indexOf(lecture.title) % COLORS.length]}
      onOpen={() => onOpen(lecture)}
      style={style}
    />
  );
  const hours = hoursOf(lectures);
  const days = WEEKDAYS.filter((w) => w < 5 || of(w).length > 0);
  const rem = (minutes: number) => `${(minutes / 60) * HOUR}rem`;

  return (
    <>
      <div className="grid gap-3 lg:hidden">
        <div role="group" aria-label={t('schedule.weekday')} className="grid grid-cols-7 gap-1">
          {WEEKDAYS.map((w) => (
            <button
              key={w}
              type="button"
              aria-pressed={w === day}
              aria-current={w === today ? 'date' : undefined}
              onClick={() => setChosen(w)}
              className="grid h-13 min-w-0 content-center justify-items-center gap-1 rounded-control border border-transparent text-sm font-semibold text-fg-muted hover:bg-accent-soft aria-pressed:bg-accent aria-pressed:text-accent-fg aria-[current=date]:border-accent"
            >
              {t(dayName(w))}
              <span
                aria-hidden="true"
                className={`size-1.5 rounded-full bg-current ${of(w).length ? '' : 'invisible'}`}
              />
            </button>
          ))}
        </div>
        {of(day).length === 0 ? (
          <p className="py-6 text-center text-sm text-fg-muted">{t('schedule.freeDay')}</p>
        ) : (
          <ul className="grid gap-2">
            {placeDay(of(day)).map(({ lecture }) => (
              <li key={lecture.id} className="grid grid-cols-[3rem_1fr] gap-2">
                <span aria-hidden="true" className="pt-2 text-sm text-fg-muted">
                  {hhmm(lecture.start_time)}
                </span>
                {block(lecture)}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div
        className="hidden lg:grid"
        style={{ gridTemplateColumns: `3.25rem repeat(${days.length}, minmax(0, 1fr))` }}
      >
        <span />
        {days.map((w) => (
          <h3
            key={w}
            aria-current={w === today ? 'date' : undefined}
            className="mx-1 mb-2 rounded-control py-1.5 text-center text-sm font-bold text-fg-muted aria-[current=date]:bg-accent aria-[current=date]:text-accent-fg"
          >
            {t(dayName(w))}
          </h3>
        ))}
        <div aria-hidden="true">
          {hours.map((hour) => (
            <p key={hour} className="text-xs text-fg-muted" style={{ height: `${HOUR}rem` }}>
              <span className="relative -top-2">{`${String(hour).padStart(2, '0')}:00`}</span>
            </p>
          ))}
        </div>
        {days.map((w) => (
          <div
            key={w}
            className={`relative border-l border-line ${w === today ? 'bg-accent/5' : ''}`}
          >
            {hours.map((hour) => (
              <div key={hour} className="border-t border-line" style={{ height: `${HOUR}rem` }} />
            ))}
            {placeDay(of(w)).map(({ lecture, lane, lanes }) =>
              block(lecture, {
                position: 'absolute',
                top: `calc(${rem(minutesOf(lecture.start_time) - hours[0] * 60)} + 1px)`,
                height: `calc(${rem(minutesOf(lecture.end_time) - minutesOf(lecture.start_time))} - 2px)`,
                left: `calc(${(lane / lanes) * 100}% + 3px)`,
                width: `calc(${100 / lanes}% - 6px)`,
              }),
            )}
          </div>
        ))}
      </div>
    </>
  );
}

interface BlockProps {
  lecture: Lecture;
  next: LectureDay | undefined;
  color: string;
  onOpen: () => void;
  style?: CSSProperties;
}

function LectureBlock({ lecture, next, color, onOpen, style }: BlockProps) {
  const { t } = useTranslation();
  const isCancelled = next?.cancelled ?? false;
  return (
    <button
      type="button"
      onClick={onOpen}
      title={lecture.title}
      style={style}
      className={`flex min-h-11 min-w-0 flex-col items-start overflow-hidden rounded-control border-l-4 px-2.5 py-1.5 text-left text-sm leading-tight ${
        isCancelled ? 'border-line bg-surface text-fg-muted' : color
      }`}
    >
      <span
        className={`line-clamp-2 max-w-full shrink-0 font-semibold break-words ${isCancelled ? 'line-through' : ''}`}
      >
        {lecture.title}
      </span>
      <span className={`mt-0.5 text-xs whitespace-nowrap ${isCancelled ? 'line-through' : ''}`}>
        {hhmm(lecture.start_time)}–{hhmm(lecture.end_time)}
      </span>
      {isCancelled ? (
        <span className="mt-0.5 text-xs font-semibold">{t('schedule.cancelled')}</span>
      ) : (
        next?.booking && (
          <span className="mt-0.5 flex items-center gap-1 text-xs font-semibold">
            <Icon name="car" className="size-3.5" />
            <span className="sr-only">{t('schedule.booked')} </span>
            {next.booking.spot_code}
          </span>
        )
      )}
    </button>
  );
}
