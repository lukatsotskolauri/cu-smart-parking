import type { Lecture } from '../api/schedule';

/** Monday first, as the timetable counts; the date names count from Sunday. */
export const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6];
export const dayName = (weekday: number) => `date.weekdays.${(weekday + 1) % 7}`;
export const hhmm = (time: string) => time.slice(0, 5);

export const minutesOf = (time: string) => {
  const [hours, minutes] = time.split(':').map(Number);
  return hours * 60 + minutes;
};

/** The full hours the grid has to show: at least 09 to 17. */
export function hoursOf(lectures: Lecture[]): number[] {
  const first = Math.min(9, ...lectures.map((l) => Math.floor(minutesOf(l.start_time) / 60)));
  const last = Math.max(17, ...lectures.map((l) => Math.ceil(minutesOf(l.end_time) / 60)));
  return Array.from({ length: last - first }, (_, i) => first + i);
}

export interface Placed {
  lecture: Lecture;
  /** Lectures at the same time stand side by side: the place from the left, and of how many. */
  lane: number;
  lanes: number;
}

/** The lectures of one day in order, and their places if some overlap. */
export function placeDay(lectures: Lecture[]): Placed[] {
  const sorted = [...lectures].sort(
    (a, b) => minutesOf(a.start_time) - minutesOf(b.start_time) || a.id - b.id,
  );
  const placed: Placed[] = [];
  let group: Placed[] = [];
  let laneEnds: number[] = [];
  const closeGroup = () => {
    group.forEach((p) => (p.lanes = laneEnds.length));
    group = [];
    laneEnds = [];
  };
  for (const lecture of sorted) {
    const start = minutesOf(lecture.start_time);
    if (laneEnds.every((end) => end <= start)) closeGroup();
    const free = laneEnds.findIndex((end) => end <= start);
    const lane = free === -1 ? laneEnds.length : free;
    laneEnds[lane] = minutesOf(lecture.end_time);
    const item = { lecture, lane, lanes: 1 };
    group.push(item);
    placed.push(item);
  }
  closeGroup();
  return placed;
}
