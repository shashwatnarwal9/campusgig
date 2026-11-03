import { type FormEvent, useRef, useState } from 'react';

import { Alert } from '../ui/Alert';
import { Button } from '../ui/Button';
import { formatDate, formatPaise } from '../../lib/format';
import { formatBytes, sha256Hex } from '../../lib/hash';
import { errorMessage, newIdempotencyKey } from '../../services/apiClient';
import { contractApi } from '../../services/contractApi';
import type { ContractDetail } from '../../types/application';

interface ContractActionsProps {
  contract: ContractDetail;
  role: 'poster' | 'worker';
  onChange: (contract: ContractDetail) => void;
}

/** What the signed-in party can do next, per SRS Figure 3.1. */
export function ContractActions({ contract, role, onChange }: ContractActionsProps) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [disputing, setDisputing] = useState(false);
  const [reason, setReason] = useState('');
  // Confirming pays the worker; a retry after a failure must reuse its key.
  const confirmKey = useRef<string | null>(null);

  const run = async (name: string, action: () => Promise<ContractDetail>) => {
    setError(null);
    setBusy(name);
    try {
      onChange(await action());
      setDisputing(false);
      setReason('');
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  const confirm = () => {
    confirmKey.current ??= newIdempotencyKey();
    const key = confirmKey.current;
    return run('confirm', async () => {
      const updated = await contractApi.confirm(contract.id, key);
      confirmKey.current = null;
      return updated;
    });
  };

  const submitDispute = (event: FormEvent) => {
    event.preventDefault();
    if (reason.trim().length < 10) {
      setError('Describe the problem in at least 10 characters.');
      return;
    }
    void run('dispute', () => contractApi.raiseDispute(contract.id, reason.trim()));
  };

  const revisionsLeft = contract.max_revisions - contract.revisions_used;
  const { status } = contract;

  let body: JSX.Element | null = null;
  if (role === 'worker' && (status === 'ACCEPTED' || status === 'REVISION')) {
    body = <DeliverForm contract={contract} onDelivered={onChange} />;
  } else if (status === 'DELIVERED') {
    body = (
      <>
        <p className="field__hint">
          {role === 'poster'
            ? 'Review the delivered work. If you do nothing, payment is released automatically'
            : 'Waiting for the poster to review. Payment is released automatically'}{' '}
          on {contract.confirmation_deadline ? formatDate(contract.confirmation_deadline) : '—'}.
        </p>
        <div className="contract-actions__row">
          {role === 'poster' ? (
            <>
              <Button onClick={confirm} loading={busy === 'confirm'} disabled={busy !== null}>
                Confirm and release {formatPaise(contract.amount_paise)}
              </Button>
              <Button
                variant="secondary"
                onClick={() => run('revision', () => contractApi.requestRevision(contract.id))}
                loading={busy === 'revision'}
                disabled={busy !== null || revisionsLeft <= 0}
              >
                Request revision ({revisionsLeft} left)
              </Button>
            </>
          ) : null}
          <Button
            variant="ghost"
            onClick={() => setDisputing((open) => !open)}
            disabled={busy !== null}
          >
            Raise a dispute
          </Button>
        </div>
        {disputing ? (
          <form className="contract-actions__dispute" onSubmit={submitDispute}>
            <label className="field__label" htmlFor="dispute-reason">
              What went wrong?
            </label>
            <textarea
              id="dispute-reason"
              className="field__input"
              rows={4}
              maxLength={2000}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
            <p className="field__hint">
              An administrator reviews the evidence. The funds stay in escrow until they rule.
            </p>
            <Button type="submit" variant="secondary" loading={busy === 'dispute'}>
              Submit dispute
            </Button>
          </form>
        ) : null}
      </>
    );
  } else if (role === 'poster' && (status === 'ACCEPTED' || status === 'REVISION')) {
    body = (
      <p className="field__hint">
        Waiting for the worker to deliver by {formatDate(contract.deadline)}. If the deadline
        passes with nothing delivered, the contract goes to an administrator.
      </p>
    );
  } else if (status === 'DISPUTED') {
    body = (
      <p className="field__hint">
        An administrator is reviewing this contract. {formatPaise(contract.escrow_held_paise)}{' '}
        stays in escrow until they rule.
      </p>
    );
  }

  if (!body) return null;
  return (
    <section className="summary-card contract-actions" aria-label="Contract actions">
      <h2 className="summary-card__title">Next step</h2>
      {error ? <Alert tone="error">{error}</Alert> : null}
      {body}
    </section>
  );
}

function DeliverForm({
  contract,
  onDelivered,
}: {
  contract: ContractDetail;
  onDelivered: (contract: ContractDetail) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState('');
  const [stage, setStage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!file) {
      setError('Choose a file to deliver.');
      return;
    }
    try {
      setStage('Preparing upload');
      const ticket = await contractApi.uploadTicket(contract.id);
      if (file.size > ticket.max_bytes) {
        setError(`The file must be at most ${formatBytes(ticket.max_bytes)}.`);
        return;
      }
      setStage('Uploading');
      const [sha256] = await Promise.all([sha256Hex(file), contractApi.uploadFile(ticket, file)]);
      setStage('Recording delivery');
      onDelivered(
        await contractApi.submitDeliverable(contract.id, {
          object_key: ticket.object_key,
          sha256,
          filename: file.name,
          note: note.trim() || null,
        }),
      );
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setStage(null);
    }
  };

  return (
    <form className="contract-actions__deliver" onSubmit={submit} noValidate>
      {contract.status === 'REVISION' ? (
        <Alert tone="info">The poster asked for a revision. Upload the updated work.</Alert>
      ) : null}
      <label className="field__label" htmlFor="deliverable-file">
        Deliverable file
      </label>
      <input
        id="deliverable-file"
        type="file"
        onChange={(event) => setFile(event.target.files?.[0] ?? null)}
      />
      <label className="field__label" htmlFor="deliverable-note">
        Note for the poster (optional)
      </label>
      <textarea
        id="deliverable-note"
        className="field__input"
        rows={3}
        maxLength={1000}
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      {error ? <Alert tone="error">{error}</Alert> : null}
      <Button type="submit" loading={stage !== null}>
        {stage ?? 'Deliver work'}
      </Button>
      <p className="field__hint">
        Due {formatDate(contract.deadline)}. The file&apos;s fingerprint (SHA-256) is recorded so
        it can be checked later.
      </p>
    </form>
  );
}
