import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';
import '../i18n';
import '../stores/ui';

/** Answers of the fake API: the path after /api (without the query) and the JSON to send. */
export type Routes = Record<string, unknown | ((init: RequestInit | undefined) => unknown)>;

/** Replaces fetch with the given answers; anything else fails with 404. */
export function fakeApi(routes: Routes) {
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    const key = `${init?.method ?? 'GET'} ${url.pathname.replace(/^\/api/, '')}`;
    const route = routes[key];
    if (route === undefined)
      return new Response(JSON.stringify({ detail: 'errors.not_found' }), { status: 404 });
    const body = typeof route === 'function' ? await route(init) : route;
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

export function renderWithApp(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}
