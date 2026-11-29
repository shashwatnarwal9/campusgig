import type { Poster } from './gig';

export interface Rating {
  id: string;
  contract_id: string;
  score: number;
  comment: string | null;
  created_at: string;
  rater: Poster;
  ratee: Poster;
}

export interface CapacityReputation {
  ratings_count: number;
  average_score: number | null;
}

export interface RecentRating {
  score: number;
  comment: string | null;
  capacity: 'worker' | 'poster';
  created_at: string;
}

/** Recomputed from settled contracts on every read; never stored. */
export interface ReputationSummary {
  user_id: string;
  ratings_count: number;
  average_score: number | null;
  as_worker: CapacityReputation;
  as_poster: CapacityReputation;
  distribution: Record<string, number>;
  settled_as_worker: number;
  settled_as_poster: number;
  paid_as_worker: number;
  recent?: RecentRating[];
}
