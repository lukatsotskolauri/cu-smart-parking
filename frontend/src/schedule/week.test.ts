import { describe, expect, it } from 'vitest';
import type { Lecture } from '../api/schedule';
import { hoursOf, placeDay } from './week';

const lecture = (id: number, start_time: string, end_time: string): Lecture => ({
  id,
  weekday: 0,
  start_time,
  end_time,
  title: `L${id}`,
});
const places = (lectures: Lecture[]) =>
  placeDay(lectures).map((p) => [p.lecture.id, p.lane, p.lanes]);

describe('week grid', () => {
  it('shows 09 to 17 and grows with the lectures', () => {
    expect(hoursOf([])).toEqual([9, 10, 11, 12, 13, 14, 15, 16]);
    const hours = hoursOf([lecture(1, '08:30:00', '10:00:00'), lecture(2, '18:00:00', '19:20:00')]);
    expect([hours[0], hours.at(-1)]).toEqual([8, 19]);
  });

  it('puts lectures side by side only if they overlap', () => {
    expect(
      places([
        lecture(3, '14:00:00', '15:00:00'),
        lecture(1, '09:00:00', '11:00:00'),
        lecture(2, '10:00:00', '12:00:00'),
        lecture(4, '11:00:00', '12:00:00'),
      ]),
    ).toEqual([
      [1, 0, 2],
      [2, 1, 2],
      [4, 0, 2],
      [3, 0, 1],
    ]);
  });
});
