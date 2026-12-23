import type { TFunction } from 'i18next';

/**
 * All times are shown in Tbilisi time, which is UTC+4 all year round.
 *
 * Month and day names come from our own translations: Chrome has no Georgian date names and
 * silently shows English ones.
 */
const OFFSET = '+04:00';
const OFFSET_MS = 4 * 3_600_000;

/** "2026-12-18T09:45:00.000Z", where the digits are the local time in Tbilisi. */
const localIso = (date: Date) => new Date(date.getTime() + OFFSET_MS).toISOString();

/** "09:45" */
export const formatTime = (date: Date) => localIso(date).slice(11, 16);

/** "Fri, 18 Dec" */
export function formatDay(t: TFunction, date: Date): string {
  const local = new Date(localIso(date));
  const weekday = t(`date.weekdays.${local.getUTCDay()}`);
  return `${weekday}, ${local.getUTCDate()} ${t(`date.months.${local.getUTCMonth()}`)}`;
}

/** 0 = Monday, as in the timetable. */
export const weekdayOf = (date: Date) => (new Date(localIso(date)).getUTCDay() + 6) % 7;

/** "2026-12-18 09:45" */
export const toInputValue = (date: Date) => localIso(date).slice(0, 16).replace('T', ' ');

/** "Fri, 18 Dec, 09:45–11:45"; the second day is shown only if it is another one. */
export function formatPeriod(t: TFunction, start: Date, end: Date): string {
  const [from, to] = [formatDay(t, start), formatDay(t, end)];
  const until = from === to ? formatTime(end) : ` ${to}, ${formatTime(end)}`;
  return `${from}, ${formatTime(start)}–${until}`;
}

/** The reverse of `toInputValue`; null if the text is not a real date. */
export function fromInputValue(text: string): string | null {
  const match = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})$/.exec(text.trim());
  if (!match) return null;
  const iso = `${match[1]}T${match[2]}:00${OFFSET}`;
  const date = new Date(iso);
  // JavaScript turns February 31 into March 3, so compare with the input.
  return !Number.isNaN(date.getTime()) && toInputValue(date) === `${match[1]} ${match[2]}`
    ? iso
    : null;
}

const MINUTE_MS = 60_000;
const QUARTER_MS = 15 * MINUTE_MS;

/** The next quarter of an hour that is at least five minutes away: at 09:45 this is 10:00. */
export const nextQuarter = (now: Date) =>
  new Date(Math.ceil((now.getTime() + 5 * MINUTE_MS) / QUARTER_MS) * QUARTER_MS);
