import type { PaymentOrder } from '../types/wallet';

const CHECKOUT_SRC = 'https://checkout.razorpay.com/v1/checkout.js';

interface RazorpayCheckout {
  open(): void;
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayCheckout;
  }
}

let loading: Promise<void> | null = null;

/** Loads Checkout once, on the first top-up, so the wallet page stays light. */
function loadCheckout(): Promise<void> {
  loading ??= new Promise<void>((resolve, reject) => {
    if (window.Razorpay) {
      resolve();
      return;
    }
    const script = document.createElement('script');
    script.src = CHECKOUT_SRC;
    script.onload = () => resolve();
    script.onerror = () => {
      loading = null;
      script.remove();
      reject(new Error('checkout-unavailable'));
    };
    document.head.appendChild(script);
  });
  return loading;
}

/**
 * Opens Razorpay Checkout (UPI QR, UPI apps, cards) for a server-created order.
 * Resolves true once the payer pays, false if they close it. Failed attempts stay
 * inside Checkout, which lets the payer retry.
 */
export async function payWithRazorpay(order: PaymentOrder): Promise<boolean> {
  await loadCheckout();
  const Razorpay = window.Razorpay;
  if (!Razorpay) throw new Error('checkout-unavailable');
  return new Promise((resolve) => {
    new Razorpay({
      key: order.key_id,
      order_id: order.order_id,
      amount: order.amount_paise,
      currency: 'INR',
      name: 'CampusGig',
      description: 'Wallet top-up',
      handler: () => resolve(true),
      modal: { ondismiss: () => resolve(false) },
    }).open();
  });
}
