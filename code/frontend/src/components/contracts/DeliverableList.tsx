import { useState } from 'react';

import { Alert } from '../ui/Alert';
import { Button } from '../ui/Button';
import { formatPostedAgo } from '../../lib/format';
import { formatBytes } from '../../lib/hash';
import { openSignedDownload } from '../../lib/download';
import { errorMessage } from '../../services/apiClient';
import { contractApi } from '../../services/contractApi';
import type { Deliverable } from '../../types/application';

export function DeliverableList({
  contractId,
  deliverables,
}: {
  contractId: string;
  deliverables: Deliverable[];
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const download = async (deliverable: Deliverable) => {
    setError(null);
    setBusy(deliverable.id);
    try {
      const link = await contractApi.downloadLink(contractId, deliverable.id);
      openSignedDownload(link.url);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  if (deliverables.length === 0) {
    return <p className="field__hint">Nothing has been delivered yet.</p>;
  }

  return (
    <>
      {error ? <Alert tone="error">{error}</Alert> : null}
      <ul className="deliverable-list">
        {deliverables.map((deliverable, index) => (
          <li className="deliverable-row" key={deliverable.id}>
            <div className="deliverable-row__main">
              <strong>
                #{index + 1} {deliverable.filename}
              </strong>
              <p className="field__hint">
                {formatBytes(deliverable.size_bytes)} &middot; by {deliverable.uploader.roll_no}{' '}
                &middot; {formatPostedAgo(deliverable.created_at)}
              </p>
              <code className="deliverable-row__hash" title={deliverable.sha256}>
                SHA-256 {deliverable.sha256}
              </code>
              {deliverable.note ? (
                <p className="deliverable-row__note">{deliverable.note}</p>
              ) : null}
            </div>
            <Button
              variant="secondary"
              onClick={() => download(deliverable)}
              loading={busy === deliverable.id}
            >
              Download
            </Button>
          </li>
        ))}
      </ul>
    </>
  );
}
