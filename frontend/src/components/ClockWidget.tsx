import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { errorText } from '../api/client';
import { useSetClock, useVirtualClock, type ClockUpdate } from '../api/health';
import { formatDay, formatTime, fromInputValue, toInputValue } from '../lib/time';
import { SimulatedBadge } from './badges';
import { Icon } from './Icon';
import { Popover } from './Popover';

const SPEEDS = [0, 1, 60, 600];
const STEPS = [
  { key: 'clock.minutes', count: 15, minutes: 15 },
  { key: 'clock.hours', count: 1, minutes: 60 },
  { key: 'clock.hours', count: 24, minutes: 24 * 60 },
];
const SMALL_BUTTON =
  'min-h-10 rounded-lg border border-line px-2 text-sm font-semibold hover:bg-surface disabled:opacity-60';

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
  const look = 'flex h-10 items-center gap-1.5 rounded-lg px-2 text-sm font-semibold';
  if (!devMode) return <div className={look}>{face}</div>;
  return (
    <Popover
      label={t('clock.open', { time })}
      button={face}
      buttonClassName={`${look} border border-line hover:bg-surface`}
    >
      {() => <ClockControls />}
    </Popover>
  );
}

function ClockControls() {
  const { t } = useTranslation();
  const { now, speed, getNow } = useVirtualClock();
  const clock = useSetClock();
  const [text, setText] = useState(() => toInputValue(getNow()));
  const [invalid, setInvalid] = useState(false);

  const send = (update: ClockUpdate) =>
    clock.mutate(update, { onSuccess: () => setInvalid(false) });
  const jump = (e: FormEvent) => {
    e.preventDefault();
    const set = fromInputValue(text);
    if (set) send({ set });
    else setInvalid(true);
  };

  return (
    <div className="grid gap-4 text-sm">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-base font-bold">{t('clock.title')}</h2>
          <SimulatedBadge />
        </div>
        {now && (
          <p className="font-semibold tabular-nums">
            {formatDay(t, now)}, {formatTime(now)}
          </p>
        )}
        <p className="text-fg-muted">{t('clock.hint')}</p>
      </div>
      <form onSubmit={jump} className="grid gap-1">
        <label htmlFor="clock-jump">{t('clock.jump')}</label>
        <div className="flex gap-2">
          <input
            id="clock-jump"
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-invalid={invalid}
            autoComplete="off"
            className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-base tabular-nums"
          />
          <button type="submit" disabled={clock.isPending} className={SMALL_BUTTON}>
            {t('clock.set')}
          </button>
        </div>
        {invalid && (
          <p role="alert" className="font-semibold text-danger">
            {t('clock.invalid', { example: '2026-12-18 09:45' })}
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
            className={SMALL_BUTTON}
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
              className={`${SMALL_BUTTON} ${speed === s ? 'bg-accent text-accent-fg hover:bg-accent' : ''}`}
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
