import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { AdminTabs } from '../components/admin/AdminTabs';
import { ContractStatusPill } from '../components/contracts/ContractStatusPill';
import { Pagination } from '../components/gigs/Pagination';
import { Alert } from '../components/ui/Alert';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import { OUTCOME_LABELS } from '../lib/download';
import { formatPaise, formatPostedAgo } from '../lib/format';
import { type DisputeFilter, adminApi } from '../services/adminApi';
import { errorMessage } from '../services/apiClient';
import type { DisputeSummary } from '../types/admin';
import type { Page } from '../types/gig';

const FILTERS: { value: DisputeFilter; label: string }[] = [
  { value: 'open', label: 'Open' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'all', label: 'All' },
];

export function AdminDisputesPage() {
  const [filter, setFilter] = useState<DisputeFilter>('open');
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<DisputeSummary> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    adminApi
      .disputes({ state: filter, page }, controller.signal)
      .then(setResult)
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(caught));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [filter, page]);

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1 className="dashboard__title">
            Dispute <em>Queue</em>
          </h1>
          <p className="dashboard__welcome">
            Rule from the recorded evidence. Funds stay in escrow until you do.
          </p>
        </div>
      </header>

      <AdminTabs />

      <div className="chip-row" role="tablist" aria-label="Filter disputes">
        {FILTERS.map((option) => (
          <button
            key={option.value}
            role="tab"
            type="button"
            aria-selected={filter === option.value}
            className={`chip${filter === option.value ? ' chip--active' : ''}`}
            onClick={() => {
              setFilter(option.value);
              setPage(1);
            }}
          >
            {option.label}
          </button>
        ))}
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}
      {loading ? <Spinner label="Loading disputes" /> : null}
      {!loading && !error && result?.total === 0 ? (
        <EmptyState
          title={filter === 'open' ? 'No open disputes' : 'Nothing here'}
          description="Disputes appear here when a party raises one or a delivery deadline passes."
        />
      ) : null}

      {!loading && result && result.items.length > 0 ? (
        <>
          <ul className="ledger-list">
            {result.items.map((dispute) => (
              <li className="ledger-row" key={dispute.id}>
                <div>
                  <strong>
                    <Link to={`/admin/disputes/${dispute.id}`}>{dispute.gig_title}</Link>
                  </strong>
                  <p className="field__hint">
                    {dispute.raised_by ? `Raised by ${dispute.raised_by.roll_no}` : 'Missed deadline'}{' '}
                    &middot; {formatPostedAgo(dispute.created_at)} &middot;{' '}
                    {formatPaise(dispute.amount_paise)}
                  </p>
                  <p className="deliverable-row__note">{dispute.reason}</p>
                </div>
                {dispute.outcome ? (
                  <span className="tag">{OUTCOME_LABELS[dispute.outcome]}</span>
                ) : (
                  <ContractStatusPill status={dispute.contract_status} />
                )}
              </li>
            ))}
          </ul>
          <Pagination
            page={result.page}
            totalPages={result.total_pages}
            total={result.total}
            onChange={setPage}
            itemLabel="dispute"
            ariaLabel="Dispute pages"
          />
        </>
      ) : null}
    </div>
  );
}
