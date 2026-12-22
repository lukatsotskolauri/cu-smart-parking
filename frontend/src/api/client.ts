import type { TFunction } from 'i18next';
import { useSessionStore } from '../stores/session';

/** The reason for a decision; show it with `useExplain`. */
export interface Explanation {
  ka: string;
  en: string;
}

export interface RuleResult {
  id: string;
  fired: boolean;
  conditions: { text: Explanation; holds: boolean }[];
  explanation: Explanation;
}

/** A fact or a conclusion, in words and as a formula such as ¬VIPMember(user). */
export interface Statement {
  formula: string;
  text: Explanation;
}

export interface ProofStep {
  rule_id: string;
  premises: Statement[];
  conclusion: Statement;
  explanation: Explanation;
}

export interface Proof {
  facts: Statement[];
  steps: ProofStep[];
  /** For a permission: why each rule that could forbid it did not fire. */
  not_fired: { rule_id: string; because: Statement }[];
  conclusion: Statement;
}

/** How the booking rules were judged. */
export interface Decision {
  allowed: boolean;
  explanation: Explanation;
  rules: RuleResult[];
  proof: Proof;
}

/** An API error: `key` is an i18n key and `params` are the values for its text. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public key: string,
    public params: Record<string, unknown> = {},
    /** Only if a booking rule forbids the request. */
    public decision?: Decision,
  ) {
    super(key);
  }
}

interface ErrorBody {
  detail?: unknown;
  params?: Record<string, unknown>;
  decision?: Decision;
}

/** A request that changes something; `path` starts after /api. */
export interface ApiCall {
  method: 'POST' | 'PATCH' | 'DELETE';
  path: string;
  body?: unknown;
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const { token, signOut } = useSessionStore.getState();
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  // A form (a file upload) sets its own content type with the boundary.
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';

  let res: Response;
  try {
    const payload = isForm ? body : JSON.stringify(body);
    res = await fetch(`/api${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, 'errors.network');
  }
  if (!res.ok) {
    if (res.status === 401) signOut();
    // A proxy in front of the API may answer with something other than our JSON.
    const error = (await res.json().catch(() => null)) as ErrorBody | null;
    const key = typeof error?.detail === 'string' ? error.detail : 'errors.request_failed';
    throw new ApiError(res.status, key, error?.params, error?.decision);
  }
  return res;
}

const json = async <T>(response: Promise<Response>) => (await response).json() as Promise<T>;

export const apiGet = <T>(path: string) => json<T>(send('GET', path));
export const apiGetText = async (path: string) => (await send('GET', path)).text();
export const apiGetBlob = async (path: string) => (await send('GET', path)).blob();
export const apiPost = <T>(path: string, body: unknown) => json<T>(send('POST', path, body));
export const apiCall = <T>({ method, path, body }: ApiCall) => json<T>(send(method, path, body));
export const apiPut = <T>(path: string, body: unknown) => json<T>(send('PUT', path, body));
/** For answers without a body (204). */
export const apiDelete = async (path: string) => {
  await send('DELETE', path);
};

/** Text of any error in the current language. */
export function errorText(t: TFunction, error: unknown): string {
  const fallback = t('errors.request_failed');
  return error instanceof ApiError
    ? t(error.key, { ...error.params, defaultValue: fallback })
    : fallback;
}
