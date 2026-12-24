import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { errorText } from '../api/client';
import { useSetClock, useVirtualClock, type ClockUpdate } from '../api/health';
import { formatDay, formatTime, fromInputValue, toInputValue } from '../lib/time';
import { Icon } from './Icon';
import { Popover } from './Popover';
import { SMALL_BUTTON } from './buttons';

const SPEEDS = [0, 1, 60, 600];
const INPUT =
  'h-11 w-full min-w-0 rounded-control border border-line bg-surface px-2 text-base tabular-nums md:text-sm aria-invalid:border-danger';
const STEPS = [
  { key: 'clock.minutes', count: 15, minutes: 15 },
  { key: 'clock.hours', count: 1, minutes: 60 },
  { key: 'clock.hours', count: 24, minutes: 24 * 60 },
];

export function ClockWidget() {
  const { t } = useTranslation();
  const { now, devMode } = useVirtualClock();
  if (!now) return null;

  const time = formatTime(now);
  const face = (
    <>
      <Icon name="clock" className="hidden size-4 text-fg-muted sm:block" />
      <span className="hidden text-fg-muted lg:inline">{formatDay(t, now)}</span>
      <time dateTime={now.toISOString()} className="tabular-nums">
        {time}
      </time>
    </>
  );
  const look = 'flex h-11 items-center gap-1.5 rounded-control px-2 text-sm font-semibold';
  if (!devMode) return <div className={look}>{face}</div>;
  return (
    <Popover
      label={t('clock.open', { time })}
      button={face}
      buttonClassName={`${look} border border-line hover:bg-accent-soft`}
    >
      {() => <ClockControls />}
    </Popover>
  );
}

function ClockControls() {
  const { t } = useTranslation();
  const { now, speed, getNow } = useVirtualClock();
  const clock = useSetClock();
  const [target, setTarget] = useState(() => {
    const [date, time] = toInputValue(getNow()).split(' ');
    return { date, time };
  });
  const [invalid, setInvalid] = useState(false);

  const send = (update: ClockUpdate) =>
    clock.mutate(update, { onSuccess: () => setInvalid(false) });
  const jump = (e: FormEvent) => {
    e.preventDefault();
    const set = fromInputValue(`${target.date} ${target.time}`);
    if (set) send({ set });
    else setInvalid(true);
  };

  return (
    <div className="grid gap-4 text-sm">
      <div>
        <h2 className="text-base font-bold">{t('clock.title')}</h2>
        {now && (
          <p className="font-semibold tabular-nums">
            {formatDay(t, now)}, {formatTime(now)}
          </p>
        )}
        <p className="text-fg-muted">{t('clock.hint')}</p>
      </div>
      <form onSubmit={jump} noValidate className="grid grid-cols-2 gap-2">
        <label className="grid min-w-0 gap-1">
          {t('booking.date')}
          <input
            type="date"
            value={target.date}
            onChange={(e) => setTarget({ ...target, date: e.target.value })}
            aria-invalid={invalid}
            className={INPUT}
          />
        </label>
        <label className="grid min-w-0 gap-1">
          {t('clock.time')}
          <input
            type="time"
            value={target.time}
            onChange={(e) => setTarget({ ...target, time: e.target.value })}
            aria-invalid={invalid}
            className={INPUT}
          />
        </label>
        <button type="submit" disabled={clock.isPending} className={`col-span-2 ${SMALL_BUTTON}`}>
          {t('clock.set')}
        </button>
        {invalid && (
          <p role="alert" className="col-span-2 font-semibold text-danger">
            {t('booking.invalidStart')}
          </p>
        )}
      </form>
      <div role="group" aria-label={t('clock.advance')} className="grid grid-cols-3 gap-2">
        {STEPS.map(({ key, count, minutes }) => (
          <button
            key={minutes}
            type="button"
            disabled={clock.isPending}
            onClick={() => send({ advance_minutes: minutes })}
            className={`${SMALL_BUTTON} px-1! whitespace-nowrap`}
          >
            {t(key, { count })}
          </button>
        ))}
      </div>
      <div>
        <p className="mb-1">{t('clock.speed')}</p>
        <div role="group" aria-label={t('clock.speed')} className="grid grid-cols-4 gap-2">
          {SPEEDS.map((s) => (
            <button
              key={s}
              type="button"
              aria-pressed={speed === s}
              disabled={clock.isPending}
              onClick={() => send({ speed: s })}
              className={`${SMALL_BUTTON} px-1! ${speed === s ? 'border-accent! bg-accent! text-accent-fg!' : ''}`}
            >
              {s === 0 ? t('clock.paused') : `×${s}`}
            </button>
          ))}
        </div>
      </div>
      <button
        type="button"
        disabled={clock.isPending}
        onClick={() => send({ reset: true })}
        className={SMALL_BUTTON}
      >
        {t('clock.reset')}
      </button>
      {clock.error && (
        <p role="alert" className="font-semibold text-danger">
          {errorText(t, clock.error)}
        </p>
      )}
    </div>
  );
}
