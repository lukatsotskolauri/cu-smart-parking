import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useIsMockData, useVirtualClock } from '../api/health';
import {
  useDeleteLecture,
  useSaveLecture,
  useSimulateCancellation,
  type Lecture,
  type LectureDay,
  type LectureInput,
} from '../api/schedule';
import { Icon } from '../components/Icon';
import { ErrorState } from '../components/States';
import { ICON_BUTTON, PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { formatDay } from '../lib/time';
import { WEEKDAYS, dayName, hhmm } from './week';

const FIELD = 'grid min-w-0 gap-1 text-sm font-semibold';
const INPUT =
  'h-11 w-full min-w-0 rounded-control border border-line bg-surface px-3 text-base font-normal text-fg';

interface Props {
  /** Missing for a new lecture. */
  lecture?: Lecture;
  next?: LectureDay;
  /** The chosen day of a new lecture. */
  weekday?: number;
  onClose: () => void;
}

/** Adds, changes or deletes a lecture. */
export function LectureDialog({ lecture, next, weekday = 0, onClose }: Props) {
  const { t } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const { devMode } = useVirtualClock();
  const isMock = useIsMockData();
  const save = useSaveLecture();
  const remove = useDeleteLecture();
  const cancellation = useSimulateCancellation();
  const isBusy = save.isPending || remove.isPending || cancellation.isPending;
  const error = save.error ?? remove.error ?? cancellation.error;
  const [isTouched, setTouched] = useState(false);
  const [form, setForm] = useState<LectureInput>(() => ({
    weekday: lecture?.weekday ?? weekday,
    start_time: hhmm(lecture?.start_time ?? '09:00'),
    end_time: hhmm(lecture?.end_time ?? '10:20'),
    title: lecture?.title ?? '',
  }));
  const problem = !form.title.trim()
    ? 'schedule.needTitle'
    : form.end_time <= form.start_time
      ? 'schedule.endAfterStart'
      : null;

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTouched(true);
    if (problem) return;
    save.mutate({ ...form, title: form.title.trim(), id: lecture?.id }, { onSuccess: onClose });
  };

  return (
    <dialog
      ref={dialog}
      aria-labelledby="lecture-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto max-h-[calc(100dvh-1.5rem)] w-[min(100%-1.5rem,27rem)] floating animate-enter overflow-y-auto p-4 text-fg backdrop:animate-fade backdrop:bg-backdrop sm:p-6"
    >
      <form onSubmit={submit} className="grid gap-3">
        <div className="flex items-center justify-between gap-3">
          <h2 id="lecture-title" className="text-section font-bold">
            {t(lecture ? 'schedule.editTitle' : 'schedule.addTitle')}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('common.close')}
            className={`-mr-2 ${ICON_BUTTON}`}
          >
            <Icon name="close" />
          </button>
        </div>
        <label className={FIELD}>
          {t('schedule.title')}
          <input
            autoFocus={!lecture}
            value={form.title}
            maxLength={100}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            className={INPUT}
          />
        </label>
        <label className={FIELD}>
          {t('schedule.weekday')}
          <select
            value={form.weekday}
            onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}
            className={INPUT}
          >
            {WEEKDAYS.map((w) => (
              <option key={w} value={w}>
                {t(dayName(w))}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className={FIELD}>
            {t('schedule.start')}
            <input
              type="time"
              required
              value={form.start_time}
              onChange={(e) => setForm({ ...form, start_time: e.target.value })}
              className={INPUT}
            />
          </label>
          <label className={FIELD}>
            {t('schedule.end')}
            <input
              type="time"
              required
              value={form.end_time}
              onChange={(e) => setForm({ ...form, end_time: e.target.value })}
              className={INPUT}
            />
          </label>
        </div>
        {isTouched && problem && (
          <p role="alert" className="text-sm font-semibold text-danger">
            {t(problem)}
          </p>
        )}
        {error && <ErrorState error={error} />}
        <button type="submit" disabled={isBusy} className={`mt-1 ${PRIMARY_BUTTON}`}>
          {t(lecture ? 'schedule.save' : 'schedule.add')}
        </button>
        {lecture && (
          <div className="flex flex-wrap gap-2 *:flex-1">
            {devMode && isMock && next && (
              <button
                type="button"
                disabled={isBusy}
                onClick={() =>
                  cancellation.mutate(
                    { lectureId: lecture.id, day: next.day, cancelled: !next.cancelled },
                    { onSuccess: onClose },
                  )
                }
                className={`${SECONDARY_BUTTON} whitespace-nowrap`}
              >
                {t(next.cancelled ? 'schedule.restore' : 'schedule.cancelDay', {
                  day: formatDay(t, new Date(next.start)),
                })}
              </button>
            )}
            <button
              type="button"
              disabled={isBusy}
              onClick={() => remove.mutate(lecture.id, { onSuccess: onClose })}
              className={`${SECONDARY_BUTTON} text-danger`}
            >
              <Icon name="trash" className="size-4" />
              {t('schedule.delete')}
            </button>
          </div>
        )}
      </form>
    </dialog>
  );
}
