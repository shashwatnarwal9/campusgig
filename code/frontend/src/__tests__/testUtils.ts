import { vi } from 'vitest';

export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

export interface Call {
  path: string;
  method: string;
  headers: Headers;
  body: unknown;
  search: URLSearchParams;
}

/** Replace fetch with a handler and record every call the page makes. */
export function mockFetch(handler: (call: Call) => Response): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input));
      const body = init?.body;
      const call = {
        path: url.pathname,
        search: url.searchParams,
        method: init?.method ?? 'GET',
        headers: new Headers(init?.headers),
        body: typeof body === 'string' ? JSON.parse(body) : body,
      };
      calls.push(call);
      return Promise.resolve(handler(call));
    }),
  );
  return calls;
}

export const poster = { id: 'poster-id', roll_no: '102100001', dept: 'Design', batch: 2026 };
export const worker = {
  id: 'worker-id',
  roll_no: '102100002',
  dept: 'Computer Science',
  batch: 2025,
};

export const me = (who: typeof poster, role = 'STUDENT') => ({
  ...who,
  email: `${who.id}@thapar.edu`,
  role,
  created_at: '2026-10-01T00:00:00Z',
});

export const gig = {
  id: 'gig-id',
  title: 'Design a fest poster',
  category: 'DESIGN',
  description: 'A short brief that is comfortably past the minimum length.',
  short_description: 'A short brief.',
  budget: '2000.00',
  deadline: '2099-01-01T00:00:00Z',
  duration_days: 2,
  state: 'OPEN',
  created_at: '2026-10-20T00:00:00Z',
  updated_at: '2026-10-20T00:00:00Z',
  poster,
};

export const emptyReputation = (userId: string) => ({
  user_id: userId,
  ratings_count: 0,
  average_score: null,
  as_worker: { ratings_count: 0, average_score: null },
  as_poster: { ratings_count: 0, average_score: null },
  distribution: { '1': 0, '2': 0, '3': 0, '4': 0, '5': 0 },
  settled_as_worker: 0,
  settled_as_poster: 0,
  paid_as_worker: 0,
});
