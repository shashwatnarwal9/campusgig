import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { ContractActions } from '../components/contracts/ContractActions';
import { ContractStatusPill } from '../components/contracts/ContractStatusPill';
import { DeliverableList } from '../components/contracts/DeliverableList';
import { DisputeCard } from '../components/contracts/DisputeCard';
import { RatingPanel } from '../components/contracts/RatingPanel';
import { Alert } from '../components/ui/Alert';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import {
  formatBudget,
  formatCategory,
  formatDate,
  formatPaise,
  formatPostedAgo,
} from '../lib/format';
import { useAuth } from '../hooks/useAuth';
import { ApiError, errorMessage } from '../services/apiClient';
import { contractApi } from '../services/contractApi';
import type { ContractDetail } from '../types/application';

type LoadState = 'loading' | 'ready' | 'missing' | 'error';

export function ContractDetailsPage() {
  const { contractId } = useParams<{ contractId: string }>();
  const { user } = useAuth();
  const [contract, setContract] = useState<ContractDetail | null>(null);
  const [state, setState] = useState<LoadState>('loading');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    if (!contractId) {
      setState('missing');
      return () => controller.abort();
    }
    setState('loading');
    setError(null);
    contractApi
      .get(contractId, controller.signal)
      .then((value) => {
        setContract(value);
        setState('ready');
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) return;
        if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) {
          setState('missing');
          return;
        }
        setError(errorMessage(caught));
        setState('error');
      });
    return () => controller.abort();
  }, [contractId]);

  if (state === 'loading') {
    return <div className="dashboard__loading"><Spinner label="Loading contract" /></div>;
  }
  if (state === 'missing') {
    return (
      <EmptyState
        title="Contract not found"
        description="This contract may not exist or may not belong to your account."
        action={<Link className="btn btn--primary" to="/contracts">Back to contracts</Link>}
      />
    );
  }
  if (state === 'error' || !contract) {
    return (
      <div className="dashboard">
        <Alert tone="error">{error ?? 'Could not load this contract.'}</Alert>
        <Link className="btn btn--secondary" to="/contracts">Back to contracts</Link>
      </div>
    );
  }

  // Optional on the wire: an idempotent replay may return a body stored before ratings existed.
  const ratings = contract.ratings ?? [];
  const role =
    user?.id === contract.poster.id ? 'poster' : user?.id === contract.worker.id ? 'worker' : null;

  return (
    <article className="gig-details">
      <Link className="gig-details__back" to="/contracts">&larr; Back to contracts</Link>
      <header className="gig-details__header">
        <div className="gig-details__tags">
          <span className="tag">{formatCategory(contract.gig_category)}</span>
          <ContractStatusPill status={contract.status} />
        </div>
        <h1 className="gig-details__title">{contract.gig_title}</h1>
        <p className="gig-details__meta">Contract created {formatDate(contract.created_at)}</p>
      </header>

      <div className="gig-details__body">
        <div className="gig-details__left">
          <section className="gig-details__scope">
            <h2>Frozen gig terms</h2>
            {contract.gig_description.split(/\n{2,}/).map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </section>
          {contract.dispute ? (
            <DisputeCard dispute={contract.dispute} amountPaise={contract.amount_paise} />
          ) : null}
          <section className="gig-details__scope">
            <h2>Deliverables</h2>
            <DeliverableList contractId={contract.id} deliverables={contract.deliverables} />
          </section>
          {ratings.length > 0 ? (
            <section className="gig-details__scope">
              <h2>Ratings</h2>
              <ul className="rating-list">
                {ratings.map((rating) => (
                  <li className="deliverable-row" key={rating.id}>
                    <div className="deliverable-row__main">
                      <strong>
                        {rating.rater.roll_no} rated {rating.ratee.roll_no}{' '}
                        <span className="rating-stars">{'★'.repeat(rating.score)}</span>
                      </strong>
                      {rating.comment ? (
                        <p className="deliverable-row__note">{rating.comment}</p>
                      ) : null}
                    </div>
                    <span className="field__hint">{formatPostedAgo(rating.created_at)}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          <section className="gig-details__scope">
            <h2>Status history</h2>
            <ol className="contract-history">
              {contract.history.map((event, index) => (
                <li key={`${event.created_at}-${index}`}>
                  <div>
                    <ContractStatusPill status={event.new_status} />
                    <span className="contract-history__change">
                      {event.previous_status} → {event.new_status}
                    </span>
                  </div>
                  <p className="field__hint">
                    By {event.actor ? event.actor.roll_no : 'the system'} ·{' '}
                    {formatPostedAgo(event.created_at)}
                  </p>
                </li>
              ))}
            </ol>
          </section>
        </div>
        <aside className="gig-details__aside">
          {role ? <ContractActions contract={contract} role={role} onChange={setContract} /> : null}
          {role && user ? (
            <RatingPanel contract={contract} userId={user.id} onChange={setContract} />
          ) : null}
          <div className="summary-card">
            <h2 className="summary-card__title">Agreement</h2>
            <dl className="summary-card__list">
              <div>
                <dt>Agreed amount</dt>
                <dd className="summary-card__budget">
                  {formatBudget((contract.amount_paise / 100).toFixed(2))}
                </dd>
              </div>
              <div><dt>In escrow</dt><dd>{formatPaise(contract.escrow_held_paise)}</dd></div>
              <div><dt>Deadline</dt><dd>{formatDate(contract.deadline)}</dd></div>
              <div>
                <dt>Revisions used</dt>
                <dd>{contract.revisions_used} of {contract.max_revisions}</dd>
              </div>
              {contract.duration_days ? (
                <div><dt>Expected effort</dt><dd>{contract.duration_days} days</dd></div>
              ) : null}
              <div><dt>Poster</dt><dd>{contract.poster.roll_no} · {contract.poster.dept}</dd></div>
              <div><dt>Worker</dt><dd>{contract.worker.roll_no} · {contract.worker.dept}</dd></div>
            </dl>
          </div>
          <p className="payments-note">
            The agreed amount moved from the poster&apos;s wallet into escrow when the contract
            was awarded. The worker is paid when the poster confirms the delivery, when the review
            window closes, or by an administrator&apos;s ruling. Wallet balances are simulated; no
            real money moves.
          </p>
        </aside>
      </div>
    </article>
  );
}
