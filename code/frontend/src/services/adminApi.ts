import { request } from './apiClient';
import type { DisputeCase, DisputeRuling, DisputeSummary } from '../types/admin';
import type { Page } from '../types/gig';

export type DisputeFilter = 'open' | 'resolved' | 'all';

export const adminApi = {
  disputes: (query: { state: DisputeFilter; page?: number }, signal?: AbortSignal) =>
    request<Page<DisputeSummary>>('/api/v1/admin/disputes', { query: { ...query }, signal }),

  dispute: (disputeId: string, signal?: AbortSignal) =>
    request<DisputeCase>(`/api/v1/admin/disputes/${disputeId}`, { signal }),

  /** Moves escrow; the caller keeps the key so a retried ruling cannot apply twice. */
  resolve: (disputeId: string, ruling: DisputeRuling, idempotencyKey: string) =>
    request<DisputeCase>(`/api/v1/admin/disputes/${disputeId}/resolve`, {
      method: 'POST',
      body: ruling,
      idempotencyKey,
    }),
};
