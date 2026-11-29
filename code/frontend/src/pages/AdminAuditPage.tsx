import { useEffect, useState } from 'react';

import { AdminTabs } from '../components/admin/AdminTabs';
import { Pagination } from '../components/gigs/Pagination';
import { Alert } from '../components/ui/Alert';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import { formatDate, formatPaise, formatPostedAgo } from '../lib/format';
import { type AuditGroup, adminApi } from '../services/adminApi';
import { errorMessage } from '../services/apiClient';
import type { AuditEntry } from '../types/admin';
import type { Page } from '../types/gig';

const GROUPS: { value: AuditGroup; label: string }[] = [
  { value: '', label: 'Everything' },
  { value: 'money', label: 'Money' },
  { value: 'admin', label: 'Administration' },
];

const ACTION_LABELS: Record<string, string> = {
  LEDGER_DEPOSIT: 'Wallet top-up',
  LEDGER_ESCROW_HOLD: 'Escrow hold',
  LEDGER_ESCROW_RELEASE: 'Escrow released to worker',
  LEDGER_ESCROW_REFUND: 'Escrow refunded to poster',
  LEDGER_ESCROW_SPLIT: 'Escrow split',
  DISPUTE_RESOLVED: 'Dispute resolved',
  GIG_TAKEN_DOWN: 'Gig taken down',
  ROLE_CHANGED: 'Role changed',
  RECONCILIATION_RUN: 'Reconciliation run',
};

/** One line saying what happened, from the details recorded with the entry. */
function describe(entry: AuditEntry): string {
  const d = entry.details;
  const amount = typeof d.amount_paise === 'number' ? formatPaise(d.amount_paise) : null;
  switch (entry.action) {
    case 'ROLE_CHANGED':
      return `${String(d.roll_no ?? 'A user')}: ${String(d.from)} → ${String(d.to)}${
        d.via === 'cli' ? ' (bootstrap from the command line)' : ''
      }`;
    case 'GIG_TAKEN_DOWN':
      return `"${String(d.title ?? '')}" — ${String(d.reason ?? '')}`;
    case 'DISPUTE_RESOLVED':
      return `Ruled ${String(d.outcome).toLowerCase()} on ${amount ?? 'the contract'}${
        typeof d.worker_share_paise === 'number'
          ? ` (worker ${formatPaise(d.worker_share_paise)})`
          : ''
      }`;
    case 'RECONCILIATION_RUN': {
      const failed = Array.isArray(d.failed_checks) ? d.failed_checks.length : 0;
      return d.ok ? 'All checks passed' : `${failed} check${failed === 1 ? '' : 's'} failed`;
    }
    default:
      return amount ?? '';
  }
}

export function AdminAuditPage() {
  const [group, setGroup] = useState<AuditGroup>('');
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<AuditEntry> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    adminApi
      .audit({ group, page }, controller.signal)
      .then(setResult)
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(caught));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [group, page]);

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1 className="dashboard__title">
            Audit <em>Log</em>
          </h1>
          <p className="dashboard__welcome">
            Every administrative and money-moving action, recorded with the action itself. Nobody
            can edit or delete an entry, administrators included.
          </p>
        </div>
      </header>

      <AdminTabs />

      <div className="chip-row" role="tablist" aria-label="Filter the audit log">
        {GROUPS.map((option) => (
          <button
            key={option.label}
            type="button"
            role="tab"
            aria-selected={group === option.value}
            className={`chip${group === option.value ? ' chip--active' : ''}`}
            onClick={() => {
              setGroup(option.value);
              setPage(1);
            }}
          >
            {option.label}
          </button>
        ))}
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}
      {loading && !result ? <Spinner label="Loading the audit log" /> : null}
      {result && result.items.length === 0 ? (
        <EmptyState title="Nothing recorded yet" description="Entries appear as actions happen." />
      ) : null}

      {result && result.items.length > 0 ? (
        <>
          <ol className="ledger-list audit-list">
            {result.items.map((entry) => (
              <li className="ledger-row" key={entry.id}>
                <div>
                  <strong>{ACTION_LABELS[entry.action] ?? entry.action}</strong>
                  <p className="deliverable-row__note">{describe(entry)}</p>
                  <p className="field__hint">
                    {entry.actor ? `By ${entry.actor.roll_no}` : 'By the system'} &middot;{' '}
                    <time dateTime={entry.created_at} title={formatDate(entry.created_at)}>
                      {formatPostedAgo(entry.created_at)}
                    </time>
                  </p>
                </div>
                <span className="tag">{entry.target_type.replace('_', ' ')}</span>
              </li>
            ))}
          </ol>
          <Pagination
            page={result.page}
            totalPages={result.total_pages}
            total={result.total}
            onChange={setPage}
            itemLabel="record"
            ariaLabel="Audit log pages"
          />
        </>
      ) : null}
    </div>
  );
}
