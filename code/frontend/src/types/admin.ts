import type {
  ContractDetail,
  ContractStatus,
  Deliverable,
  Dispute,
  DisputeOutcome,
} from './application';
import type { Poster } from './gig';

export interface DisputeSummary {
  id: string;
  contract_id: string;
  gig_title: string;
  amount_paise: number;
  contract_status: ContractStatus;
  reason: string;
  raised_by: Poster | null;
  outcome: DisputeOutcome | null;
  created_at: string;
  resolved_at: string | null;
}

export interface EvidenceFile extends Deliverable {
  download_url: string;
  download_expires_at: string;
}

export interface TimelineEvent {
  at: string;
  kind: 'STATUS' | 'DELIVERABLE' | 'DISPUTE' | 'RULING';
  actor: Poster | null;
  title: string;
  detail: string | null;
  deliverable: EvidenceFile | null;
}

export interface DisputeCase {
  dispute: Dispute;
  contract: ContractDetail;
  timeline: TimelineEvent[];
}

export interface DisputeRuling {
  outcome: DisputeOutcome;
  worker_share_paise?: number;
  note: string;
}
