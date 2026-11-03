import { request } from './apiClient';
import type { Page } from '../types/gig';
import type { WalletBalance, WalletEntry } from '../types/wallet';

export const walletApi = {
  balance: (signal?: AbortSignal) => request<WalletBalance>('/api/v1/wallet', { signal }),

  entries: (query: { page?: number; page_size?: number }, signal?: AbortSignal) =>
    request<Page<WalletEntry>>('/api/v1/wallet/entries', { query: { ...query }, signal }),

  /** The caller keeps the key for one top-up so a retry cannot deposit twice. */
  deposit: (amountPaise: number, idempotencyKey: string) =>
    request<WalletBalance>('/api/v1/wallet/deposits', {
      method: 'POST',
      body: { amount_paise: amountPaise },
      idempotencyKey,
    }),
};
