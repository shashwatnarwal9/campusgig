import { useState } from 'react';

import { PostGigDialog } from './PostGigDialog';
import { Alert } from '../ui/Alert';
import { Button } from '../ui/Button';
import { errorMessage } from '../../services/apiClient';
import { gigApi } from '../../services/gigApi';
import type { GigDetail } from '../../types/gig';

interface ManageGigCardProps {
  gig: GigDetail;
  onChange: (gig: GigDetail) => void;
}

/** The poster's own controls while the gig is open and unawarded (FR-3.7). */
export function ManageGigCard({ gig, onChange }: ManageGigCardProps) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (gig.state !== 'OPEN') return null;

  const withdraw = async () => {
    setError(null);
    setBusy(true);
    try {
      onChange(await gigApi.withdraw(gig.id));
      setConfirming(false);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="summary-card" aria-label="Manage gig">
      <h2 className="summary-card__title">Manage gig</h2>
      {error ? <Alert tone="error">{error}</Alert> : null}
      <p className="field__hint">
        You can change or withdraw this gig until you accept an applicant.
      </p>
      {confirming ? (
        <div className="confirm-box">
          <p>Withdraw this gig? It leaves the board and everyone waiting is declined.</p>
          <div className="contract-actions__row">
            <Button variant="danger" onClick={withdraw} loading={busy}>
              Yes, withdraw
            </Button>
            <Button variant="secondary" onClick={() => setConfirming(false)} disabled={busy}>
              Keep it
            </Button>
          </div>
        </div>
      ) : (
        <div className="contract-actions__row">
          <Button variant="secondary" onClick={() => setEditing(true)}>
            Edit gig
          </Button>
          <Button variant="ghost" onClick={() => setConfirming(true)}>
            Withdraw
          </Button>
        </div>
      )}
      <PostGigDialog
        open={editing}
        gig={gig}
        onClose={() => setEditing(false)}
        onCreated={(updated) => {
          setEditing(false);
          onChange(updated);
        }}
      />
    </section>
  );
}
