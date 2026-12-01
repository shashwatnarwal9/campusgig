import { request } from './apiClient';
import type { Page } from '../types/gig';
import type { PaymentOrder, WalletBalance, WalletEntry } from '../types/wallet';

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

  /** Opens a Razorpay order; the amount is re-read from Razorpay when crediting. */
  createOrder: (amountPaise: number) =>
    request<PaymentOrder>('/api/v1/wallet/payments/orders', {
      method: 'POST',
      body: { amount_paise: amountPaise },
    }),

  /** Safe to repeat: a paid order is credited once. */
  confirmPayment: (orderId: string) =>
    request<{ credited: boolean }>('/api/v1/wallet/payments/confirm', {
      method: 'POST',
      body: { order_id: orderId },
    }),
};
