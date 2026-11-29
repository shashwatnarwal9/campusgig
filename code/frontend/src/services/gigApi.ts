import { request } from './apiClient';
import type { MyApplication } from '../types/application';
import type {
  GigCreatePayload,
  GigDetail,
  GigQuery,
  GigSummary,
  GigUpdatePayload,
  Page,
} from '../types/gig';

export const gigApi = {
  list: (query: GigQuery, signal?: AbortSignal) =>
    request<Page<GigSummary>>('/api/v1/gigs', { query: { ...query }, signal }),

  get: (gigId: string, signal?: AbortSignal) =>
    request<GigDetail>(`/api/v1/gigs/${gigId}`, { signal }),

  create: (payload: GigCreatePayload) =>
    request<GigDetail>('/api/v1/gigs', { method: 'POST', body: payload }),

  mine: (query: Pick<GigQuery, 'page' | 'page_size'>, signal?: AbortSignal) =>
    request<Page<GigDetail>>('/api/v1/gigs/mine', { query: { ...query }, signal }),

  /** Poster only, while the gig is open and unawarded. */
  update: (gigId: string, payload: GigUpdatePayload) =>
    request<GigDetail>(`/api/v1/gigs/${gigId}`, { method: 'PATCH', body: payload }),

  /** Poster only. Pending applicants are declined. */
  withdraw: (gigId: string) =>
    request<GigDetail>(`/api/v1/gigs/${gigId}/withdraw`, { method: 'POST' }),

  /** `bidPaise` null applies at the posted budget. */
  apply: (gigId: string, message: string | null, bidPaise: number | null = null) =>
    request<MyApplication>(`/api/v1/gigs/${gigId}/apply`, {
      method: 'POST',
      body: bidPaise === null ? { message } : { message, bid_paise: bidPaise },
    }),
};
