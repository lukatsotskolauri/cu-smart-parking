import type { TFunction } from 'i18next';
import { useSessionStore } from '../stores/session';

/** An API error: `key` is an i18n key and `params` are the values for its text. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public key: string,
    public params: Record<string, unknown> = {},
  ) {
    super(key);
  }
}

interface ErrorBody {
  detail?: unknown;
  params?: Record<string, unknown>;
}

/** A request that changes something; `path` starts after /api. */
export interface ApiCall {
  method: 'POST' | 'DELETE';
  path: string;
  body?: unknown;
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const { token, signOut } = useSessionStore.getState();
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method, headers, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(0, 'errors.network');
  }
  if (!res.ok) {
    if (res.status === 401) signOut();
    // A proxy in front of the API may answer with something other than our JSON.
    const error = (await res.json().catch(() => null)) as ErrorBody | null;
    const key = typeof error?.detail === 'string' ? error.detail : 'errors.request_failed';
    throw new ApiError(res.status, key, error?.params);
  }
  return res;
}

const json = async <T>(response: Promise<Response>) => (await response).json() as Promise<T>;

export const apiGet = <T>(path: string) => json<T>(send('GET', path));
export const apiGetText = async (path: string) => (await send('GET', path)).text();
export const apiPost = <T>(path: string, body: unknown) => json<T>(send('POST', path, body));
export const apiCall = <T>({ method, path, body }: ApiCall) => json<T>(send(method, path, body));

/** Text of any error in the current language. */
export function errorText(t: TFunction, error: unknown): string {
  const fallback = t('errors.request_failed');
  return error instanceof ApiError
    ? t(error.key, { ...error.params, defaultValue: fallback })
    : fallback;
}
