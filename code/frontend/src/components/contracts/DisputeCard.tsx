import { OUTCOME_LABELS } from '../../lib/download';
import { formatPaise, formatPostedAgo } from '../../lib/format';
import type { Dispute } from '../../types/application';

export function DisputeCard({ dispute, amountPaise }: { dispute: Dispute; amountPaise: number }) {
  return (
    <section className="gig-details__scope">
      <h2>Dispute</h2>
      <p className="field__hint">
        {dispute.raised_by
          ? `Raised by ${dispute.raised_by.roll_no}`
          : 'Opened automatically: the delivery deadline passed'}{' '}
        &middot; {formatPostedAgo(dispute.created_at)}
      </p>
      <p>{dispute.reason}</p>
      {dispute.outcome ? (
        <div className="dispute-ruling">
          <strong>{OUTCOME_LABELS[dispute.outcome]}</strong>
          {dispute.outcome === 'SPLIT' && dispute.worker_share_paise !== null ? (
            <p className="field__hint">
              Worker {formatPaise(dispute.worker_share_paise)} &middot; poster{' '}
              {formatPaise(amountPaise - dispute.worker_share_paise)}
            </p>
          ) : null}
          {dispute.resolution_note ? <p>{dispute.resolution_note}</p> : null}
        </div>
      ) : (
        <p className="field__hint">Waiting for an administrator to rule.</p>
      )}
    </section>
  );
}
