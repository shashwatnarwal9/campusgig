import { newIdempotencyKey, request } from './apiClient';
import type {
  ContractDetail,
  ContractSummary,
  SignedLink,
  UploadReceipt,
  UploadTicket,
} from '../types/application';
import type { Page } from '../types/gig';

const base = (contractId: string) => `/api/v1/contracts/${contractId}`;

export const contractApi = {
  list: (query: { page?: number; page_size?: number }, signal?: AbortSignal) =>
    request<Page<ContractSummary>>('/api/v1/contracts', { query: { ...query }, signal }),

  get: (contractId: string, signal?: AbortSignal) =>
    request<ContractDetail>(base(contractId), { signal }),

  /** Worker only: a short-lived signed address to upload one file to. */
  uploadTicket: (contractId: string) =>
    request<UploadTicket>(`${base(contractId)}/deliverables/upload-url`, { method: 'POST' }),

  /** The file goes straight to the signed address; the server hashes what it stored. */
  uploadFile: (ticket: UploadTicket, file: Blob) =>
    request<UploadReceipt>(ticket.url, { method: 'PUT', blob: file }),

  submitDeliverable: (
    contractId: string,
    payload: { object_key: string; sha256: string; filename: string; note: string | null },
  ) =>
    request<ContractDetail>(`${base(contractId)}/deliverables`, {
      method: 'POST',
      body: payload,
      idempotencyKey: newIdempotencyKey(),
    }),

  downloadLink: (contractId: string, deliverableId: string) =>
    request<SignedLink>(`${base(contractId)}/deliverables/${deliverableId}/download-url`),

  requestRevision: (contractId: string) =>
    request<ContractDetail>(`${base(contractId)}/revision`, {
      method: 'POST',
      idempotencyKey: newIdempotencyKey(),
    }),

  /** Releases escrow to the worker, so it always carries an idempotency key. */
  confirm: (contractId: string, idempotencyKey: string = newIdempotencyKey()) =>
    request<ContractDetail>(`${base(contractId)}/confirm`, { method: 'POST', idempotencyKey }),

  /** Either party, once settled: rate the other 1 to 5, once. */
  rate: (contractId: string, score: number, comment: string | null) =>
    request<ContractDetail>(`${base(contractId)}/ratings`, {
      method: 'POST',
      body: comment ? { score, comment } : { score },
    }),

  raiseDispute: (contractId: string, reason: string) =>
    request<ContractDetail>(`${base(contractId)}/dispute`, {
      method: 'POST',
      body: { reason },
      idempotencyKey: newIdempotencyKey(),
    }),
};
