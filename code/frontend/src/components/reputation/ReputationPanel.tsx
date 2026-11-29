import { useEffect, useState } from 'react';

import { ReputationBadge } from './ReputationBadge';
import { Spinner } from '../ui/Spinner';
import { formatPostedAgo } from '../../lib/format';
import { userApi } from '../../services/userApi';
import type { ReputationSummary } from '../../types/reputation';

interface ReputationPanelProps {
  userId: string;
  title?: string;
  /** Compact form for a sidebar card: no distribution or comments. */
  compact?: boolean;
}

export function ReputationPanel({ userId, title = 'Reputation', compact }: ReputationPanelProps) {
  const [reputation, setReputation] = useState<ReputationSummary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    userApi
      .reputation(userId, controller.signal)
      .then(setReputation)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [userId]);

  if (failed) return null;
  if (!reputation) {
    return compact ? null : <Spinner label="Loading reputation" />;
  }

  const total = reputation.ratings_count || 1;
  return (
    <section className={compact ? 'reputation reputation--compact' : 'reputation'}>
      <h2 className={compact ? 'summary-card__title' : 'panel__title'}>{title}</h2>
      <ReputationBadge reputation={reputation} />
      <dl className="summary-card__list">
        <div>
          <dt>As a worker</dt>
          <dd>
            <ReputationBadge reputation={reputation} capacity="worker" />
          </dd>
        </div>
        <div>
          <dt>As a poster</dt>
          <dd>
            <ReputationBadge reputation={reputation} capacity="poster" />
          </dd>
        </div>
        <div>
          <dt>Settled contracts</dt>
          <dd>
            {reputation.settled_as_worker} worked &middot; {reputation.settled_as_poster} posted
          </dd>
        </div>
      </dl>
      {compact || reputation.ratings_count === 0 ? null : (
        <>
          <ol className="rating-bars" aria-label="Score distribution">
            {['5', '4', '3', '2', '1'].map((score) => {
              const count = reputation.distribution[score] ?? 0;
              return (
                <li key={score}>
                  <span>{score}★</span>
                  <span className="rating-bars__track">
                    <span
                      className="rating-bars__fill"
                      style={{ width: `${(count / total) * 100}%` }}
                    />
                  </span>
                  <span>{count}</span>
                </li>
              );
            })}
          </ol>
          {reputation.recent && reputation.recent.length > 0 ? (
            <ul className="rating-comments">
              {reputation.recent.map((item, index) => (
                <li key={`${item.created_at}-${index}`}>
                  <strong>{'★'.repeat(item.score)}</strong>{' '}
                  <span className="field__hint">
                    as {item.capacity} &middot; {formatPostedAgo(item.created_at)}
                  </span>
                  {item.comment ? <p>{item.comment}</p> : null}
                </li>
              ))}
            </ul>
          ) : null}
        </>
      )}
      <p className="field__hint">Worked out from settled contracts only, every time it is shown.</p>
    </section>
  );
}
