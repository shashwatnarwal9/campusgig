import { AnimatePresence, motion } from 'framer-motion';
import { useCallback, useEffect, useState } from 'react';

import { StatusPill } from './StatusPill';
import { ReputationBadge } from '../reputation/ReputationBadge';
import { Alert } from '../ui/Alert';
import { Button } from '../ui/Button';
import { Spinner } from '../ui/Spinner';
import { formatPaise, formatPostedAgo, rupeesToPaise } from '../../lib/format';
import { errorMessage } from '../../services/apiClient';
import { applicationApi } from '../../services/applicationApi';
import type { ApplicationStatus, GigApplicant } from '../../types/application';
import type { GigDetail } from '../../types/gig';

interface ApplicantListProps {
  gigId: string;
  gig: GigDetail;
  /** Accepting someone closes the gig, so the parent has to refetch it. */
  onChange: () => void;
}

export function ApplicantList({ gigId, gig, onChange }: ApplicantListProps) {
  const [applicants, setApplicants] = useState<GigApplicant[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [countering, setCountering] = useState<string | null>(null);
  const [counterAmount, setCounterAmount] = useState('');

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setApplicants(await applicationApi.forGig(gigId, signal));
      } catch (caught) {
        if (signal?.aborted) return;
        setError(errorMessage(caught));
      }
    },
    [gigId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const decide = async (applicationId: string, status: ApplicationStatus) => {
    setError(null);
    setBusy(applicationId);
    try {
      await applicationApi.setStatus(applicationId, status);
      await load();
      onChange();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  const sendCounter = async (applicationId: string) => {
    setError(null);
    const amount = rupeesToPaise(counterAmount);
    if (amount === null) {
      setError('Enter the counter-offer as a positive amount in rupees.');
      return;
    }
    setBusy(applicationId);
    try {
      const updated = await applicationApi.counter(applicationId, amount);
      setApplicants((current) =>
        current?.map((item) => (item.id === updated.id ? updated : item)) ?? current,
      );
      setCountering(null);
      setCounterAmount('');
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  const canDecide = gig.state === 'OPEN';

  if (!applicants) {
    return (
      <section className="gig-details__scope">
        <h2>Applicants</h2>
        <Spinner label="Loading applicants" />
      </section>
    );
  }

  return (
    <section className="gig-details__scope">
      <h2>Applicants ({applicants.length})</h2>
      {error ? <Alert tone="error">{error}</Alert> : null}

      {applicants.length === 0 ? (
        <p className="field__hint">Nobody has applied yet.</p>
      ) : (
        <ul className="applicant-list">
          <AnimatePresence initial={false}>
            {applicants.map((applicant) => (
              <motion.li
                key={applicant.id}
                className="applicant-row"
                layout
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2 }}
              >
                <div className="applicant-row__who">
                  <span className="applicant-row__name">
                    <strong>{applicant.applicant.roll_no}</strong>
                    <ReputationBadge reputation={applicant.reputation} capacity="worker" />
                  </span>
                  <span className="field__hint">
                    {applicant.applicant.dept} &middot; Batch {applicant.applicant.batch} &middot;{' '}
                    {formatPostedAgo(applicant.created_at)}
                  </span>
                  <p className="applicant-row__price">
                    Asks <strong>{formatPaise(applicant.offer_paise)}</strong>
                    {applicant.bid_paise === null ? ' (your posted pay)' : ' (their bid)'}
                    {applicant.counter_paise !== null ? (
                      <span className="field__hint">
                        {' '}
                        &middot; you offered {formatPaise(applicant.counter_paise)}, waiting for
                        them to accept
                      </span>
                    ) : null}
                  </p>
                  {applicant.message ? (
                    <p className="applicant-row__message">{applicant.message}</p>
                  ) : null}
                  {countering === applicant.id ? (
                    <div className="counter-form">
                      <label className="sr-only" htmlFor={`counter-${applicant.id}`}>
                        Counter-offer in rupees
                      </label>
                      <input
                        id={`counter-${applicant.id}`}
                        className="field__input"
                        inputMode="decimal"
                        placeholder="Amount in ₹"
                        value={counterAmount}
                        onChange={(event) => setCounterAmount(event.target.value)}
                      />
                      <Button
                        variant="secondary"
                        onClick={() => sendCounter(applicant.id)}
                        loading={busy === applicant.id}
                      >
                        Send
                      </Button>
                      <Button variant="ghost" onClick={() => setCountering(null)}>
                        Cancel
                      </Button>
                    </div>
                  ) : null}
                </div>

                <div className="applicant-row__actions">
                  <StatusPill status={applicant.status} />
                  {applicant.status === 'APPLIED' && canDecide ? (
                    <>
                      {countering === applicant.id ? null : (
                        <Button
                          variant="ghost"
                          onClick={() => {
                            setCountering(applicant.id);
                            setCounterAmount('');
                          }}
                          disabled={busy !== null}
                        >
                          Counter-offer
                        </Button>
                      )}
                      <Button
                        variant="secondary"
                        onClick={() => decide(applicant.id, 'REJECTED')}
                        loading={busy === applicant.id}
                      >
                        Decline
                      </Button>
                      <Button
                        onClick={() => decide(applicant.id, 'ACCEPTED')}
                        loading={busy === applicant.id}
                      >
                        Accept at {formatPaise(applicant.offer_paise)}
                      </Button>
                    </>
                  ) : null}
                </div>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </section>
  );
}
