import { type FormEvent, useState } from 'react';

import { Alert } from '../ui/Alert';
import { Button } from '../ui/Button';
import { errorMessage } from '../../services/apiClient';
import { contractApi } from '../../services/contractApi';
import type { ContractDetail } from '../../types/application';

const SETTLED = new Set(['RELEASED', 'REFUNDED', 'SPLIT']);

interface RatingPanelProps {
  contract: ContractDetail;
  userId: string;
  onChange: (contract: ContractDetail) => void;
}

/** FR-8.6: once settled, each party rates the other once, 1 to 5. */
export function RatingPanel({ contract, userId, onChange }: RatingPanelProps) {
  const [score, setScore] = useState(0);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!SETTLED.has(contract.status)) return null;

  const mine = (contract.ratings ?? []).find((rating) => rating.rater.id === userId);
  const other = contract.poster.id === userId ? contract.worker : contract.poster;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (score < 1) {
      setError('Choose a score from 1 to 5 stars.');
      return;
    }
    setError(null);
    setBusy(true);
    try {
      onChange(await contractApi.rate(contract.id, score, comment.trim() || null));
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="summary-card" aria-label="Rate this contract">
      <h2 className="summary-card__title">Rating</h2>
      {mine ? (
        <p className="field__hint">
          You rated {other.roll_no} <strong>{'★'.repeat(mine.score)}</strong> ({mine.score} of
          5). Ratings cannot be changed.
        </p>
      ) : (
        <form className="contract-actions__dispute" onSubmit={submit} noValidate>
          <p className="field__hint">How did working with {other.roll_no} go?</p>
          <div className="star-input" role="radiogroup" aria-label="Score">
            {[1, 2, 3, 4, 5].map((value) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={score === value}
                aria-label={`${value} star${value === 1 ? '' : 's'}`}
                className={`star-input__star${value <= score ? ' star-input__star--on' : ''}`}
                onClick={() => setScore(value)}
              >
                ★
              </button>
            ))}
          </div>
          <label className="field__label" htmlFor="rating-comment">
            Comment (optional)
          </label>
          <textarea
            id="rating-comment"
            className="field__input"
            rows={3}
            maxLength={1000}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
          {error ? <Alert tone="error">{error}</Alert> : null}
          <Button type="submit" loading={busy}>
            Submit rating
          </Button>
          <p className="field__hint">You can rate once. It counts toward their reputation.</p>
        </form>
      )}
    </section>
  );
}
