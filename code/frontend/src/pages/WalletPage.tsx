import { motion } from 'framer-motion';
import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { StatCard } from '../components/applications/StatCard';
import { Pagination } from '../components/gigs/Pagination';
import { Alert } from '../components/ui/Alert';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import { TextField } from '../components/ui/TextField';
import { formatPaise, formatPostedAgo, rupeesToPaise } from '../lib/format';
import { payWithRazorpay } from '../lib/razorpay';
import { errorMessage, newIdempotencyKey } from '../services/apiClient';
import { walletApi } from '../services/walletApi';
import type { Page } from '../types/gig';
import type { LedgerReason, WalletBalance, WalletEntry } from '../types/wallet';

/** Matches the backend cap on a single top-up. */
const MAX_DEPOSIT_PAISE = 1_000_000_00;
/** Razorpay refuses orders under ₹1. */
const MIN_GATEWAY_PAISE = 1_00;

const REASON_LABELS: Record<LedgerReason, string> = {
  DEPOSIT: 'Funds added',
  ESCROW_HOLD: 'Held in escrow',
  ESCROW_RELEASE: 'Escrow released',
  ESCROW_REFUND: 'Escrow refunded',
  ESCROW_SPLIT: 'Escrow split',
};

export function WalletPage() {
  const [balance, setBalance] = useState<WalletBalance | null>(null);
  const [entries, setEntries] = useState<Page<WalletEntry> | null>(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);

  const [amount, setAmount] = useState('');
  const [amountError, setAmountError] = useState<string | null>(null);
  const [depositError, setDepositError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // One key per top-up: a retry after a failed request reuses it, so the server
  // can never apply the same top-up twice.
  const pendingKey = useRef<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [nextBalance, nextEntries] = await Promise.all([
          walletApi.balance(signal),
          walletApi.entries({ page, page_size: 20 }, signal),
        ]);
        setBalance(nextBalance);
        setEntries(nextEntries);
        setError(null);
      } catch (caught) {
        if (signal?.aborted) return;
        setError(errorMessage(caught));
      }
    },
    [page],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const changeAmount = (value: string) => {
    setAmount(value);
    setAmountError(null);
    pendingKey.current = null;
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setDepositError(null);
    setNotice(null);
    const paise = rupeesToPaise(amount);
    if (paise === null) {
      setAmountError('Enter an amount in rupees, with at most two decimal places.');
      return;
    }
    if (paise > MAX_DEPOSIT_PAISE) {
      setAmountError(`A single top-up can be at most ${formatPaise(MAX_DEPOSIT_PAISE)}.`);
      return;
    }
    if (balance?.razorpay_key_id) {
      if (paise < MIN_GATEWAY_PAISE) {
        setAmountError(`A top-up must be at least ${formatPaise(MIN_GATEWAY_PAISE)}.`);
        return;
      }
      await payOnline(paise);
      return;
    }

    pendingKey.current ??= newIdempotencyKey();
    setSaving(true);
    try {
      setBalance(await walletApi.deposit(paise, pendingKey.current));
      pendingKey.current = null;
      setAmount('');
      setNotice(`${formatPaise(paise)} added to your available balance.`);
      if (page === 1) await load();
      else setPage(1);
    } catch (caught) {
      setDepositError(errorMessage(caught));
    } finally {
      setSaving(false);
    }
  };

  const payOnline = async (paise: number) => {
    setSaving(true);
    let orderId: string | null = null;
    try {
      const order = await walletApi.createOrder(paise);
      orderId = order.order_id;
      if (!(await payWithRazorpay(order))) return;
      const { credited } = await walletApi.confirmPayment(order.order_id);
      setAmount('');
      setNotice(
        credited
          ? `${formatPaise(paise)} added to your available balance.`
          : 'Payment received. It will show in your balance within a minute.',
      );
      if (page === 1) await load();
      else setPage(1);
    } catch (caught) {
      if (caught instanceof Error && caught.message === 'checkout-unavailable') {
        setDepositError('Could not open the payment window. Check your connection and try again.');
      } else if (orderId) {
        // Checkout may have taken the money; Razorpay's webhook credits it anyway.
        setDepositError(
          `We could not confirm payment ${orderId} yet. If you paid, it will show in your balance within a few minutes.`,
        );
      } else {
        setDepositError(errorMessage(caught));
      }
    } finally {
      setSaving(false);
    }
  };

  if (error && !balance) {
    return <Alert tone="error">{error}</Alert>;
  }
  if (!balance || !entries) {
    return (
      <div className="dashboard__loading">
        <Spinner label="Loading your wallet" />
      </div>
    );
  }

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1 className="dashboard__title">
            Your <em>Wallet</em>
          </h1>
          <p className="dashboard__welcome">
            Accepting an applicant moves the gig amount from your available balance into escrow.
          </p>
        </div>
      </header>

      <motion.div
        className="stat-row"
        initial="hidden"
        animate="visible"
        variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.05 } } }}
      >
        <StatCard
          label="Available"
          value={formatPaise(balance.available_paise)}
          tone="success"
          note="Free to commit to a gig"
        />
        <StatCard
          label="In escrow"
          value={formatPaise(balance.held_paise)}
          note="Held for contracts you awarded"
        />
      </motion.div>

      <form className="wallet-topup" onSubmit={submit} noValidate>
        <TextField
          label="Add funds (₹)"
          inputMode="decimal"
          placeholder="1500"
          value={amount}
          onChange={(event) => changeAmount(event.target.value)}
          error={amountError}
        />
        <Button type="submit" loading={saving}>
          Add funds
        </Button>
      </form>
      {depositError ? <Alert tone="error">{depositError}</Alert> : null}
      {notice ? <Alert tone="success">{notice}</Alert> : null}

      <p className="payments-note">
        {balance.razorpay_key_id
          ? 'Pay securely with UPI (scan the QR or pick your UPI app) or a card, through Razorpay.'
          : 'Top-ups are simulated. No payment gateway is configured: the ledger records value, and no real money moves.'}
      </p>

      <div className="section-head">
        <span className="section-head__bar" aria-hidden="true" />
        <h2 className="section-head__title">Statement</h2>
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}
      {entries.total === 0 ? (
        <EmptyState
          title="No activity yet"
          description="Add funds to your wallet before you accept an applicant on one of your gigs."
        />
      ) : (
        <>
          <ul className="ledger-list">
            {entries.items.map((entry) => (
              <li className="ledger-row" key={entry.id}>
                <div>
                  <strong>{REASON_LABELS[entry.reason]}</strong>
                  <p className="field__hint">
                    {entry.account_kind === 'HELD' ? 'Escrow' : 'Available'} &middot;{' '}
                    {formatPostedAgo(entry.created_at)}
                    {entry.contract_id && entry.gig_title ? (
                      <>
                        {' '}
                        &middot; <Link to={`/contracts/${entry.contract_id}`}>{entry.gig_title}</Link>
                      </>
                    ) : null}
                  </p>
                </div>
                <span
                  className={`ledger-row__amount ledger-row__amount--${
                    entry.amount_paise > 0 ? 'in' : 'out'
                  }`}
                >
                  {entry.amount_paise > 0 ? '+' : '−'}
                  {formatPaise(Math.abs(entry.amount_paise))}
                </span>
              </li>
            ))}
          </ul>
          <Pagination
            page={entries.page}
            totalPages={entries.total_pages}
            total={entries.total}
            onChange={setPage}
            itemLabel="record"
            ariaLabel="Statement pages"
          />
        </>
      )}
    </div>
  );
}
