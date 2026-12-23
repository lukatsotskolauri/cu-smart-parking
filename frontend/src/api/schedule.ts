import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSessionStore } from '../stores/session';
import type { Recommendation } from './agent';
import { apiDelete, apiGet, apiPost, apiPut } from './client';

export interface Lecture {
  id: number;
  /** 0 = Monday */
  weekday: number;
  start_time: string;
  end_time: string;
  title: string;
}

export type LectureInput = Omit<Lecture, 'id'>;

export interface LectureDay {
  lecture_id: number;
  title: string;
  day: string;
  start: string;
  end: string;
  cancelled: boolean;
  booking: { id: number; spot_code: string; status: string } | null;
}

export interface Upcoming {
  days: LectureDay[];
  /** A booking for every lecture day (or block of lectures) without one. */
  suggestions: Recommendation[];
}

const LECTURES = ['me', 'lectures'];

export function useLectures() {
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return useQuery({
    queryKey: LECTURES,
    queryFn: () => apiGet<Lecture[]>('/schedule/lectures'),
    enabled: isLoggedIn,
    retry: 1,
  });
}

export function useUpcoming() {
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  return useQuery({
    queryKey: ['me', 'upcoming'],
    queryFn: () => apiGet<Upcoming>('/schedule/upcoming'),
    enabled: isLoggedIn,
    refetchInterval: 60_000,
    retry: 1,
  });
}

/** Every change to the schedule changes the suggestions and the assistant's advice too. */
function useScheduleChange<Variables, Result>(mutationFn: (v: Variables) => Promise<Result>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  });
}

export const useSaveLecture = () =>
  useScheduleChange(({ id, ...lecture }: LectureInput & { id?: number }) =>
    id === undefined
      ? apiPost<Lecture>('/schedule/lectures', lecture)
      : apiPut<Lecture>(`/schedule/lectures/${id}`, lecture),
  );

export const useDeleteLecture = () =>
  useScheduleChange((id: number) => apiDelete(`/schedule/lectures/${id}`));

export const useLoadTimetable = () =>
  useScheduleChange(() => apiPost<Lecture[]>('/schedule/load-timetable', {}));

/** The university timetable cancels a lecture on one day, or takes it back (simulated, dev mode). */
export const useSimulateCancellation = () =>
  useScheduleChange(
    ({ lectureId, day, cancelled }: { lectureId: number; day: string; cancelled: boolean }) =>
      apiPost<{ notified: number; day: string }>(`/dev/lectures/${lectureId}/cancel`, {
        day,
        cancelled,
      }),
  );
