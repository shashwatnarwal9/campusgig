import type { ReputationSummary } from '../../types/reputation';

interface ReputationBadgeProps {
  reputation: ReputationSummary | null | undefined;
  /** Which capacity to summarise; overall by default. */
  capacity?: 'worker' | 'poster';
}

/** "★ 4.5 · 3 ratings", or a quiet note for someone with no settled ratings yet. */
export function ReputationBadge({ reputation, capacity }: ReputationBadgeProps) {
  if (!reputation) return null;
  const figures =
    capacity === 'worker'
      ? reputation.as_worker
      : capacity === 'poster'
        ? reputation.as_poster
        : reputation;
  if (!figures.ratings_count || figures.average_score === null) {
    return <span className="reputation-badge reputation-badge--new">No ratings yet</span>;
  }
  const count = figures.ratings_count;
  return (
    <span
      className="reputation-badge"
      title={`Average of ${count} rating${count === 1 ? '' : 's'} on settled contracts`}
    >
      <span aria-hidden="true">★</span> {figures.average_score.toFixed(1)}
      <span className="reputation-badge__count">
        {' '}
        &middot; {count} rating{count === 1 ? '' : 's'}
      </span>
    </span>
  );
}
