import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import type { SpotStatus, ZoneSpots } from './parking';

/** Current status by spot id. */
export type LiveStatuses = ReadonlyMap<number, { status: SpotStatus; leaving_at: string | null }>;

/** The server sends something at least every 5 seconds; after this silence it is gone. */
const SILENCE_MS = 15_000;
const MAX_DELAY_MS = 10_000;
/** Changes that arrive within this time are drawn together, so a busy lot does not redraw the
 * map for every message. */
export const BATCH_MS = 250;

const url = () => `${window.location.origin.replace(/^http/, 'ws')}/ws/occupancy`;

/** Spot statuses pushed by the server; null while there is no connection. */
export function useLiveStatuses(): LiveStatuses | null {
  const queryClient = useQueryClient();
  const [statuses, setStatuses] = useState<LiveStatuses | null>(null);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let current: LiveStatuses | null = null;
    let failures = 0;
    let retryTimer: number | undefined;
    let silenceTimer: number | undefined;
    let batchTimer: number | undefined;

    const publish = () => {
      batchTimer ??= window.setTimeout(() => {
        batchTimer = undefined;
        setStatuses(current);
      }, BATCH_MS);
    };

    const drop = () => {
      window.clearTimeout(silenceTimer);
      window.clearTimeout(batchTimer);
      batchTimer = undefined;
      if (!socket) return;
      // A dead connection may report its end much later, so stop listening to it now.
      socket.onmessage = socket.onclose = null;
      socket.close();
      socket = null;
    };

    const onLost = () => {
      drop();
      if (current) {
        // Keep what we know until the next regular request.
        const last = current;
        queryClient.setQueriesData<ZoneSpots>(
          { queryKey: ['spots'] },
          (zone) =>
            zone && {
              ...zone,
              spots: zone.spots.map((s) => ({ ...s, ...last.get(s.id) })),
            },
        );
        current = null;
        setStatuses(null);
      }
      // 0.5 s, 1 s, 2 s, … with some randomness, so clients do not all return at once.
      const delay = Math.min(MAX_DELAY_MS, 500 * 2 ** failures) * (0.75 + Math.random() / 2);
      failures += 1;
      window.clearTimeout(retryTimer);
      retryTimer = window.setTimeout(connect, delay);
    };

    const expectMessage = () => {
      window.clearTimeout(silenceTimer);
      silenceTimer = window.setTimeout(onLost, SILENCE_MS);
    };

    function connect() {
      window.clearTimeout(retryTimer);
      socket = new WebSocket(url());
      expectMessage();
      socket.onclose = onLost;
      socket.onmessage = (event: MessageEvent<string>) => {
        failures = 0;
        expectMessage();
        // The first message of a connection contains every spot, later ones only the changes.
        const { spots, leaving } = JSON.parse(event.data) as {
          spots: Record<string, SpotStatus>;
          leaving: Record<string, string>;
        };
        const changes = Object.entries(spots);
        if (changes.length === 0) return;
        const next = new Map(current);
        for (const [id, status] of changes) {
          next.set(Number(id), { status, leaving_at: leaving[id] ?? null });
        }
        current = next;
        publish();
      };
    }

    const onOnline = () => {
      if (socket) return;
      failures = 0;
      connect();
    };

    connect();
    window.addEventListener('online', onOnline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.clearTimeout(retryTimer);
      drop();
    };
  }, [queryClient]);

  return statuses;
}
