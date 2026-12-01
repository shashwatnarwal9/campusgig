import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { formatPaise, rupeesToPaise } from '../lib/format';
import { WalletPage } from '../pages/WalletPage';

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

const emptyPage = { items: [], page: 1, page_size: 20, total: 0, total_pages: 1 };

afterEach(() => vi.unstubAllGlobals());

describe('rupeesToPaise', () => {
  it.each([
    ['1500', 150000],
    ['1,500.5', 150050],
    ['0.01', 1],
    [' 12.34 ', 1234],
  ])('parses %s', (input, expected) => {
    expect(rupeesToPaise(input)).toBe(expected);
  });

  it.each(['', '0', '0.00', '-5', '1.234', 'abc', '1e3', '12345678'])('rejects %s', (input) => {
    expect(rupeesToPaise(input)).toBeNull();
  });
});

describe('wallet page', () => {
  it('shows balances and the statement', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL) => {
        const path = new URL(String(input)).pathname;
        if (path === '/api/v1/wallet') {
          return Promise.resolve(json(200, { available_paise: 550000, held_paise: 450000 }));
        }
        return Promise.resolve(
          json(200, {
            ...emptyPage,
            total: 1,
            items: [
              {
                id: 'entry-id',
                transaction_id: 'txn-id',
                reason: 'ESCROW_HOLD',
                account_kind: 'HELD',
                amount_paise: 450000,
                contract_id: 'contract-id',
                gig_title: 'Build a student portfolio',
                created_at: '2026-10-20T00:00:00Z',
              },
            ],
          }),
        );
      }),
    );
    render(
      <MemoryRouter>
        <WalletPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText(formatPaise(550000))).toBeInTheDocument();
    expect(screen.getByText('Held in escrow')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Build a student portfolio' })).toHaveAttribute(
      'href',
      '/contracts/contract-id',
    );
  });

  it('retries a failed top-up with the same idempotency key', async () => {
    const deposits: { key: string | null; body: unknown }[] = [];
    let failNext = true;
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const path = new URL(String(input)).pathname;
        if (path === '/api/v1/wallet/deposits') {
          const headers = new Headers(init?.headers);
          deposits.push({ key: headers.get('Idempotency-Key'), body: JSON.parse(String(init?.body)) });
          if (failNext) {
            failNext = false;
            return Promise.resolve(
              json(503, { detail: { code: 'unavailable', message: 'Try again shortly.' } }),
            );
          }
          return Promise.resolve(json(201, { available_paise: 150050, held_paise: 0 }));
        }
        if (path === '/api/v1/wallet') {
          return Promise.resolve(json(200, { available_paise: 0, held_paise: 0 }));
        }
        return Promise.resolve(json(200, emptyPage));
      }),
    );
    render(
      <MemoryRouter>
        <WalletPage />
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText('Add funds (₹)'), {
      target: { value: '1500.50' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add funds' }));
    expect(await screen.findByText('Try again shortly.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Add funds' }));
    expect(await screen.findByText(/added to your available balance/)).toBeInTheDocument();

    expect(deposits).toHaveLength(2);
    expect(deposits[0].body).toEqual({ amount_paise: 150050 });
    expect(deposits[0].key).toBeTruthy();
    expect(deposits[1].key).toBe(deposits[0].key);
  });

  it('validates the amount before calling the server', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) =>
      Promise.resolve(
        new URL(String(input)).pathname === '/api/v1/wallet'
          ? json(200, { available_paise: 0, held_paise: 0 })
          : json(200, emptyPage),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);
    render(
      <MemoryRouter>
        <WalletPage />
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText('Add funds (₹)'), { target: { value: '12.345' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add funds' }));
    expect(await screen.findByText(/at most two decimal places/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/deposits'))).toBe(false);
  });

  it('pays through Razorpay Checkout when the gateway is on, then confirms the order', async () => {
    const calls: { path: string; body: unknown }[] = [];
    let checkoutOptions: Record<string, unknown> = {};
    vi.stubGlobal(
      'Razorpay',
      vi.fn((options: Record<string, unknown>) => {
        checkoutOptions = options;
        return { open: () => (options.handler as () => void)() };
      }),
    );
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const path = new URL(String(input)).pathname;
        if (init?.method === 'POST') calls.push({ path, body: JSON.parse(String(init.body)) });
        if (path === '/api/v1/wallet/payments/orders') {
          return Promise.resolve(
            json(201, { key_id: 'rzp_test_key', order_id: 'order_ABC', amount_paise: 50000 }),
          );
        }
        if (path === '/api/v1/wallet/payments/confirm') {
          return Promise.resolve(json(200, { credited: true }));
        }
        if (path === '/api/v1/wallet') {
          return Promise.resolve(
            json(200, { available_paise: 0, held_paise: 0, razorpay_key_id: 'rzp_test_key' }),
          );
        }
        return Promise.resolve(json(200, emptyPage));
      }),
    );
    render(
      <MemoryRouter>
        <WalletPage />
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText('Add funds (₹)'), { target: { value: '500' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add funds' }));
    expect(await screen.findByText(/added to your available balance/)).toBeInTheDocument();

    expect(checkoutOptions).toMatchObject({ key: 'rzp_test_key', order_id: 'order_ABC' });
    expect(calls).toEqual([
      { path: '/api/v1/wallet/payments/orders', body: { amount_paise: 50000 } },
      { path: '/api/v1/wallet/payments/confirm', body: { order_id: 'order_ABC' } },
    ]);
  });
});
