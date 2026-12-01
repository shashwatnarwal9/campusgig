import { motion } from 'framer-motion';
import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';

import { ApplicantList } from '../components/applications/ApplicantList';
import { ApplyPanel } from '../components/applications/ApplyPanel';
import { ManageGigCard } from '../components/gigs/ManageGigCard';
import { TakedownCard } from '../components/gigs/TakedownCard';
import { ReputationPanel } from '../components/reputation/ReputationPanel';
import { Alert } from '../components/ui/Alert';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import { useAuth } from '../hooks/useAuth';
import {
  formatBudget,
  formatCategory,
  formatDate,
  formatGigState,
  formatPostedAgo,
  formatRelativeDays,
} from '../lib/format';
import { ApiError, errorMessage } from '../services/apiClient';
import { gigApi } from '../services/gigApi';
import type { GigDetail } from '../types/gig';

type Status = 'loading' | 'ready' | 'missing' | 'error';

export function GigDetailsPage() {
  const { gigId } = useParams<{ gigId: string }>();
  const { user } = useAuth();
  // Owned gigs open under /my-gigs so the sidebar and back link stay on My Gigs.
  const fromMine = useLocation().pathname.startsWith('/my-gigs');
  const back = fromMine ? { to: '/my-gigs', label: 'Back to my gigs' } : { to: '/gigs', label: 'Back to gigs' };
  const [gig, setGig] = useState<GigDetail | null>(null);
  const [status, setStatus] = useState<Status>('loading');
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    (signal?: AbortSignal) => {
      if (!gigId) {
        setStatus('missing');
        return;
      }
      setStatus('loading');
      gigApi
        .get(gigId, signal)
        .then((detail) => {
          setGig(detail);
          setStatus('ready');
        })
        .catch((caught: unknown) => {
          if (signal?.aborted) return;
          // A malformed id comes back as a 422, which for the reader means the
          // same thing as a 404: there is no such gig.
          if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) {
            setStatus('missing');
            return;
          }
          setError(errorMessage(caught));
          setStatus('error');
        });
    },
    [gigId],
  );

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  if (status === 'loading') {
    return (
      <div className="gig-details__loading">
        <Spinner label="Loading gig" />
      </div>
    );
  }

  if (status === 'missing') {
    return (
      <div className="gig-details">
        <EmptyState
          title="Gig not found"
          description="This gig may have been closed or the link is wrong."
          action={
            <Link className="btn btn--primary" to={back.to}>
              {back.label}
            </Link>
          }
        />
      </div>
    );
  }

  if (status === 'error' || !gig) {
    return (
      <div className="gig-details">
        <Alert tone="error">{error ?? 'Could not load this gig.'}</Alert>
        <Link className="btn btn--secondary" to={back.to}>
          {back.label}
        </Link>
      </div>
    );
  }

  const isMine = user?.id === gig.poster.id;
  const isAdmin = user?.role === 'ADMIN';

  return (
    <motion.article
      className="gig-details"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, ease: 'easeOut' }}
    >
      <Link className="gig-details__back" to={back.to}>
        &larr; {back.label}
      </Link>

      <header className="gig-details__header">
        <div className="gig-details__tags">
          <span className="tag">{formatCategory(gig.category)}</span>
          <span className={`tag tag--${gig.state === 'OPEN' ? 'state' : 'closed'}`}>
            {formatGigState(gig.state)}
          </span>
          {isMine ? <span className="tag tag--mine">Your gig</span> : null}
        </div>
        <h1 className="gig-details__title">{gig.title}</h1>
        <p className="gig-details__meta">
          Posted {formatPostedAgo(gig.created_at)} on {formatDate(gig.created_at)}
        </p>
      </header>

      {gig.state === 'TAKEN_DOWN' ? (
        <Alert tone="error">
          An administrator took this gig down
          {gig.taken_down_at ? ` on ${formatDate(gig.taken_down_at)}` : ''}:{' '}
          {gig.takedown_reason ?? 'it breaks the platform rules.'}
        </Alert>
      ) : null}

      <div className="gig-details__body">
        <div className="gig-details__left">
          <section className="gig-details__scope">
            <h2>Scope</h2>
            {gig.description.split(/\n{2,}/).map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </section>

          {isMine ? (
            <ApplicantList gigId={gig.id} gig={gig} onChange={() => load()} />
          ) : null}
        </div>

        <aside className="gig-details__aside">
          {isMine ? <ManageGigCard gig={gig} onChange={setGig} /> : null}
          {isAdmin && !isMine ? <TakedownCard gig={gig} onChange={setGig} /> : null}
          <div className="summary-card">
            <h2 className="summary-card__title">Summary</h2>
            <dl className="summary-card__list">
              <div>
                <dt>Pay</dt>
                <dd className="summary-card__budget">{formatBudget(gig.budget)}</dd>
              </div>
              <div>
                <dt>Deadline</dt>
                <dd>
                  {formatDate(gig.deadline)}
                  <span className="summary-card__note"> ({formatRelativeDays(gig.deadline)})</span>
                </dd>
              </div>
              {gig.duration_days ? (
                <div>
                  <dt>Expected effort</dt>
                  <dd>
                    {gig.duration_days} day{gig.duration_days === 1 ? '' : 's'}
                  </dd>
                </div>
              ) : null}
              <div>
                <dt>Status</dt>
                <dd>{formatGigState(gig.state)}</dd>
              </div>
            </dl>
          </div>

          <div className="summary-card">
            <h2 className="summary-card__title">Posted by</h2>
            <dl className="summary-card__list">
              <div>
                <dt>Roll number</dt>
                <dd>{gig.poster.roll_no}</dd>
              </div>
              <div>
                <dt>Department</dt>
                <dd>{gig.poster.dept}</dd>
              </div>
              <div>
                <dt>Batch</dt>
                <dd>{gig.poster.batch}</dd>
              </div>
            </dl>
          </div>

          {isMine ? null : (
            <div className="summary-card">
              <ReputationPanel userId={gig.poster.id} title="Poster's reputation" compact />
            </div>
          )}

          {isMine || (isAdmin && gig.state !== 'OPEN') ? null : <ApplyPanel gig={gig} />}
        </aside>
      </div>
    </motion.article>
  );
}
