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

export interface AdminUser {
  id: string;
  email: string;
  roll_no: string;
  dept: string;
  batch: number;
  role: 'STUDENT' | 'ADMIN';
  created_at: string;
}

export interface AuditEntry {
  id: string;
  created_at: string;
  /** Null when the system acted. */
  actor: Poster | null;
  action: string;
  target_type: string;
  target_id: string | null;
  details: Record<string, unknown>;
}

export interface ReconciliationCheck {
  code: string;
  label: string;
  expected: number;
  actual: number;
  ok: boolean;
}

export interface ReconciliationReport {
  generated_at: string;
  ok: boolean;
  checks: ReconciliationCheck[];
  contract_mismatches: {
    contract_id: string;
    gig_title: string;
    status: ContractStatus;
    expected_held_paise: number;
    actual_held_paise: number;
  }[];
  account_mismatches: {
    user_id: string | null;
    roll_no: string | null;
    expected_held_paise: number;
    actual_held_paise: number;
  }[];
  totals: {
    deposited_paise: number;
    available_paise: number;
    held_paise: number;
    platform_paise: number;
    escrow_owed_paise: number;
  };
}

/** Counted live from the database; aggregate figures only. */
export interface PlatformStats {
  registered_users: number;
  new_users_7d: number;
  open_gigs: number;
  gigs_posted: number;
  contracts_live: number;
  contracts_completed: number;
  ratings: number;
  average_rating: number | null;
}

export interface AdminOverview extends PlatformStats {
  users_by_role: Record<string, number>;
  gigs_by_state: Record<string, number>;
  applications_by_status: Record<string, number>;
  contracts_by_status: Record<string, number>;
  open_disputes: number;
  escrow_held_paise: number;
  deposited_paise: number;
}
