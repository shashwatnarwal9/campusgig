import type { GigSummary, Poster } from './gig';
import type { Rating, ReputationSummary } from './reputation';

export const APPLICATION_STATUSES = [
  'APPLIED',
  'ACCEPTED',
  'REJECTED',
  'COMPLETED',
  'WITHDRAWN',
] as const;

export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number];

export interface MyApplication {
  id: string;
  status: ApplicationStatus;
  message: string | null;
  /** The applicant's price in paise; null means the posted budget. */
  bid_paise: number | null;
  /** The poster's counter-offer, waiting for the applicant to accept it. */
  counter_paise: number | null;
  /** What an award would pay right now. */
  offer_paise: number;
  created_at: string;
  updated_at: string;
  gig: GigSummary;
}

export interface GigApplicant {
  id: string;
  status: ApplicationStatus;
  message: string | null;
  bid_paise: number | null;
  counter_paise: number | null;
  offer_paise: number;
  created_at: string;
  applicant: Poster;
  reputation: ReputationSummary | null;
}

export interface ApplicationSummary {
  total: number;
  applied: number;
  accepted: number;
  rejected: number;
  completed: number;
  withdrawn: number;
  /** What escrow has paid this student, from the ledger. */
  earned: string;
  /** Agreed amount of their contracts that have not settled yet. */
  in_progress_value: string;
}

export interface MyApplications {
  summary: ApplicationSummary;
  items: MyApplication[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export const CONTRACT_STATUSES = [
  'OPEN',
  'ACCEPTED',
  'DELIVERED',
  'REVISION',
  'DISPUTED',
  'RELEASED',
  'REFUNDED',
  'SPLIT',
] as const;

export type ContractStatus = (typeof CONTRACT_STATUSES)[number];

export interface ContractHistoryItem {
  previous_status: ContractStatus;
  new_status: ContractStatus;
  /** Null when the system acted, such as a release when the review window closed. */
  actor: Poster | null;
  created_at: string;
}

export interface Deliverable {
  id: string;
  filename: string;
  size_bytes: number;
  sha256: string;
  note: string | null;
  created_at: string;
  uploader: Poster;
}

export type DisputeOutcome = 'RELEASED' | 'REFUNDED' | 'SPLIT';

export interface Dispute {
  id: string;
  reason: string;
  created_at: string;
  /** Null when the system opened it because the delivery deadline passed. */
  raised_by: Poster | null;
  outcome: DisputeOutcome | null;
  worker_share_paise: number | null;
  resolution_note: string | null;
  resolved_at: string | null;
}

export interface SignedLink {
  /** Relative to the API origin; valid for a few minutes. */
  url: string;
  expires_at: string;
}

export interface UploadTicket extends SignedLink {
  object_key: string;
  max_bytes: number;
}

export interface UploadReceipt {
  object_key: string;
  sha256: string;
  size_bytes: number;
}

export interface ContractSummary {
  id: string;
  gig_id: string;
  status: ContractStatus;
  gig_title: string;
  amount_paise: number;
  created_at: string;
  poster: Poster;
  worker: Poster;
}

export interface ContractDetail extends ContractSummary {
  application_id: string;
  gig_description: string;
  gig_category: GigSummary['category'];
  deadline: string;
  duration_days: number | null;
  confirmation_deadline: string | null;
  revisions_used: number;
  updated_at: string;
  history: ContractHistoryItem[];
  deliverables: Deliverable[];
  dispute: Dispute | null;
  /** Each party's rating of the other, once settled. Absent in bodies stored before M7. */
  ratings?: Rating[];
  max_revisions: number;
  /** Still held in escrow for this contract, read from the ledger. */
  escrow_held_paise: number;
}
