import { mediaUrl } from '../services/apiClient';
import type { DisputeOutcome } from '../types/application';

/** Follow a fresh short-lived link; the server always serves it as a download. */
export function openSignedDownload(url: string): void {
  window.location.assign(mediaUrl(url) ?? url);
}

export const OUTCOME_LABELS: Record<DisputeOutcome, string> = {
  RELEASED: 'Ruled for the worker',
  REFUNDED: 'Ruled for the poster',
  SPLIT: 'Split between both parties',
};
