import { type FormEvent, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { ContractStatusPill } from '../components/contracts/ContractStatusPill';
import { Alert } from '../components/ui/Alert';
import { Button } from '../components/ui/Button';
import { Spinner } from '../components/ui/Spinner';
import { OUTCOME_LABELS, openSignedDownload } from '../lib/download';
import { formatDate, formatPaise, formatPostedAgo, rupeesToPaise } from '../lib/format';
import { formatBytes } from '../lib/hash';
import { adminApi } from '../services/adminApi';
import { errorMessage, newIdempotencyKey } from '../services/apiClient';
import type { DisputeCase } from '../types/admin';
import type { DisputeOutcome } from '../types/application';

export function AdminDisputePage() {
  const { disputeId } = useParams<{ disputeId: string }>();
  const [data, setData] = useState<DisputeCase | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!disputeId) return;
    const controller = new AbortController();
    adminApi
      .dispute(disputeId, controller.signal)
      .then(setData)
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(caught));
      });
    return () => controller.abort();
  }, [disputeId]);

  if (error && !data) {
    return (
      <div className="dashboard">
        <Alert tone="error">{error}</Alert>
        <Link className="btn btn--secondary" to="/admin/disputes">
          Back to disputes
        </Link>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="dashboard__loading">
        <Spinner label="Loading dispute" />
      </div>
    );
  }

  const { contract, dispute, timeline } = data;
  return (
    <article className="gig-details">
      <Link className="gig-details__back" to="/admin/disputes">
        &larr; Back to disputes
      </Link>
      <header className="gig-details__header">
        <div className="gig-details__tags">
          <ContractStatusPill status={contract.status} />
        </div>
        <h1 className="gig-details__title">{contract.gig_title}</h1>
        <p className="gig-details__meta">
          Poster {contract.poster.roll_no} &middot; Worker {contract.worker.roll_no} &middot;{' '}
          {formatPaise(contract.amount_paise)}
        </p>
      </header>

      <div className="gig-details__body">
        <div className="gig-details__left">
          <section className="gig-details__scope">
            <h2>Evidence timeline</h2>
            <ol className="contract-history">
              {timeline.map((event, index) => {
                const file = event.deliverable;
                return (
                <li key={`${event.at}-${index}`}>
                  <div>
                    <span className="tag">{event.kind}</span>
                    <strong>{event.title}</strong>
                  </div>
                  <p className="field__hint">
                    {event.actor ? event.actor.roll_no : 'System'} &middot;{' '}
                    {formatPostedAgo(event.at)}
                  </p>
                  {event.detail ? <p>{event.detail}</p> : null}
                  {file ? (
                    <div className="deliverable-row__main">
                      <code className="deliverable-row__hash">SHA-256 {file.sha256}</code>
                      <p className="field__hint">{formatBytes(file.size_bytes)}</p>
                      <Button
                        variant="secondary"
                        onClick={() => openSignedDownload(file.download_url)}
                      >
                        Download {file.filename}
                      </Button>
                    </div>
                  ) : null}
                </li>
                );
              })}
            </ol>
          </section>
          <section className="gig-details__scope">
            <h2>Agreed terms</h2>
            <p>{contract.gig_description}</p>
            <p className="field__hint">
              Deadline {formatDate(contract.deadline)} &middot; revisions used{' '}
              {contract.revisions_used} of {contract.max_revisions}
            </p>
          </section>
        </div>
        <aside className="gig-details__aside">
          {dispute.outcome ? (
            <div className="summary-card">
              <h2 className="summary-card__title">Ruling</h2>
              <p>
                <strong>{OUTCOME_LABELS[dispute.outcome]}</strong>
              </p>
              {dispute.worker_share_paise !== null ? (
                <p className="field__hint">
                  Worker {formatPaise(dispute.worker_share_paise)} &middot; poster{' '}
                  {formatPaise(contract.amount_paise - dispute.worker_share_paise)}
                </p>
              ) : null}
              <p>{dispute.resolution_note}</p>
            </div>
          ) : (
            <RulingForm data={data} onResolved={setData} />
          )}
        </aside>
      </div>
    </article>
  );
}

function RulingForm({
  data,
  onResolved,
}: {
  data: DisputeCase;
  onResolved: (data: DisputeCase) => void;
}) {
  const amount = data.contract.amount_paise;
  const [outcome, setOutcome] = useState<DisputeOutcome>('RELEASED');
  const [share, setShare] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // A ruling moves escrow: a retry after a failure reuses the same key.
  const key = useRef<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    let workerShare: number | undefined;
    if (outcome === 'SPLIT') {
      const paise = rupeesToPaise(share);
      if (paise === null || paise >= amount) {
        setError(`Enter the worker's share, more than ₹0 and less than ${formatPaise(amount)}.`);
        return;
      }
      workerShare = paise;
    }
    if (note.trim().length < 10) {
      setError('Explain the ruling in at least 10 characters.');
      return;
    }
    key.current ??= newIdempotencyKey();
    setSaving(true);
    try {
      onResolved(
        await adminApi.resolve(
          data.dispute.id,
          { outcome, worker_share_paise: workerShare, note: note.trim() },
          key.current,
        ),
      );
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="summary-card" onSubmit={submit} noValidate>
      <h2 className="summary-card__title">Rule on this dispute</h2>
      <p className="field__hint">{formatPaise(amount)} is held in escrow.</p>
      <fieldset className="ruling-options">
        <legend className="field__label">Outcome</legend>
        {(Object.keys(OUTCOME_LABELS) as DisputeOutcome[]).map((value) => (
          <label key={value}>
            <input
              type="radio"
              name="outcome"
              value={value}
              checked={outcome === value}
              onChange={() => setOutcome(value)}
            />{' '}
            {OUTCOME_LABELS[value]}
          </label>
        ))}
      </fieldset>
      {outcome === 'SPLIT' ? (
        <div className="field">
          <label className="field__label" htmlFor="worker-share">
            Worker&apos;s share (₹)
          </label>
          <input
            id="worker-share"
            className="field__input"
            inputMode="decimal"
            value={share}
            onChange={(event) => setShare(event.target.value)}
          />
        </div>
      ) : null}
      <label className="field__label" htmlFor="ruling-note">
        Reason for the ruling
      </label>
      <textarea
        id="ruling-note"
        className="field__input"
        rows={4}
        maxLength={2000}
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      {error ? <Alert tone="error">{error}</Alert> : null}
      <Button type="submit" loading={saving}>
        Record ruling
      </Button>
    </form>
  );
}
