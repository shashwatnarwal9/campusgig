import { request } from './apiClient';
import type {
  AdminOverview,
  AdminUser,
  AuditEntry,
  DisputeCase,
  DisputeRuling,
  DisputeSummary,
  ReconciliationReport,
} from '../types/admin';
import type { GigDetail } from '../types/gig';
import type { Page } from '../types/gig';

export type DisputeFilter = 'open' | 'resolved' | 'all';
export type AuditGroup = 'money' | 'admin' | '';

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

  /** Remove a prohibited open gig (FR-8.8). */
  takeDown: (gigId: string, reason: string) =>
    request<GigDetail>(`/api/v1/admin/gigs/${gigId}/takedown`, {
      method: 'POST',
      body: { reason },
    }),

  users: (
    query: { q?: string; role?: AdminUser['role'] | ''; page?: number },
    signal?: AbortSignal,
  ) => request<Page<AdminUser>>('/api/v1/admin/users', { query: { ...query }, signal }),

  /** Grant or revoke administrator (FR-2.8). Audited. */
  setRole: (userId: string, role: AdminUser['role']) =>
    request<AdminUser>(`/api/v1/admin/users/${userId}/role`, { method: 'POST', body: { role } }),

  audit: (query: { group?: AuditGroup; page?: number }, signal?: AbortSignal) =>
    request<Page<AuditEntry>>('/api/v1/admin/audit', { query: { ...query }, signal }),

  /** Each run is itself recorded in the audit log. */
  reconcile: () => request<ReconciliationReport>('/api/v1/admin/reconciliation', { method: 'POST' }),

  overview: (signal?: AbortSignal) =>
    request<AdminOverview>('/api/v1/admin/stats', { signal }),
};
