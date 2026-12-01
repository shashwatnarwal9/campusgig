export interface WalletBalance {
  available_paise: number;
  held_paise: number;
  /** Present when the server takes real payments through Razorpay. */
  razorpay_key_id?: string;
}

export interface PaymentOrder {
  key_id: string;
  order_id: string;
  amount_paise: number;
}

export type LedgerReason =
  | 'DEPOSIT'
  | 'ESCROW_HOLD'
  | 'ESCROW_RELEASE'
  | 'ESCROW_REFUND'
  | 'ESCROW_SPLIT';

export interface WalletEntry {
  id: string;
  transaction_id: string;
  reason: LedgerReason;
  account_kind: 'AVAILABLE' | 'HELD';
  /** Negative is money leaving the account, positive is money arriving. */
  amount_paise: number;
  contract_id: string | null;
  gig_title: string | null;
  created_at: string;
}
