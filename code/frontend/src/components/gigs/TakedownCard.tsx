import { type FormEvent, useState } from 'react';

import { Alert } from '../ui/Alert';
import { Button } from '../ui/Button';
import { errorMessage } from '../../services/apiClient';
import { adminApi } from '../../services/adminApi';
import type { GigDetail } from '../../types/gig';

interface TakedownCardProps {
  gig: GigDetail;
  onChange: (gig: GigDetail) => void;
}

/** Administrators only: remove a prohibited open gig (FR-8.8). */
export function TakedownCard({ gig, onChange }: TakedownCardProps) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (gig.state !== 'OPEN') return null;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (reason.trim().length < 10) {
      setError('Give the poster a reason of at least 10 characters.');
      return;
    }
    setError(null);
    setBusy(true);
    try {
      onChange(await adminApi.takeDown(gig.id, reason.trim()));
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="summary-card" aria-label="Moderation">
      <h2 className="summary-card__title">Moderation</h2>
      {open ? (
        <form className="contract-actions__dispute" onSubmit={submit} noValidate>
          <label className="field__label" htmlFor="takedown-reason">
            Why is this gig prohibited?
          </label>
          <textarea
            id="takedown-reason"
            className="field__input"
            rows={3}
            maxLength={1000}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <p className="field__hint">
            The poster sees this reason. Pending applicants are declined. This is recorded in the
            audit log.
          </p>
          {error ? <Alert tone="error">{error}</Alert> : null}
          <div className="contract-actions__row">
            <Button type="submit" variant="danger" loading={busy}>
              Take down gig
            </Button>
            <Button variant="secondary" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <Button variant="secondary" onClick={() => setOpen(true)}>
          Take down this gig
        </Button>
      )}
    </section>
  );
}
