import { newIdempotencyKey, request } from './apiClient';
import type { ApplicationStatus, GigApplicant, MyApplication, MyApplications } from '../types/application';

interface MyApplicationsQuery {
  page?: number;
  page_size?: number;
  status?: ApplicationStatus;
}

export const applicationApi = {
  mine: (query: MyApplicationsQuery, signal?: AbortSignal) =>
    request<MyApplications>('/api/v1/applications/me', { query: { ...query }, signal }),

  /** Accepting moves the gig budget into escrow, so every decision carries a key. */
  setStatus: (
    applicationId: string,
    status: ApplicationStatus,
    idempotencyKey: string = newIdempotencyKey(),
  ) =>
    request<MyApplication>(`/api/v1/applications/${applicationId}`, {
      method: 'PATCH',
      body: { status },
      idempotencyKey,
    }),

  forGig: (gigId: string, signal?: AbortSignal) =>
    request<GigApplicant[]>(`/api/v1/gigs/${gigId}/applications`, { signal }),

  /** Applicant only, before the application is accepted. */
  withdraw: (applicationId: string) =>
    request<MyApplication>(`/api/v1/applications/${applicationId}/withdraw`, { method: 'POST' }),

  /** Poster only: propose a different price. It binds once the applicant accepts. */
  counter: (applicationId: string, amountPaise: number) =>
    request<GigApplicant>(`/api/v1/applications/${applicationId}/counter`, {
      method: 'POST',
      body: { amount_paise: amountPaise },
    }),

  /** Applicant only: the poster's counter-offer becomes their bid. */
  acceptCounter: (applicationId: string) =>
    request<MyApplication>(`/api/v1/applications/${applicationId}/accept-counter`, {
      method: 'POST',
    }),
};
