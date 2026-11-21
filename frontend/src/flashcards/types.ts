export const REVIEW_OUTCOMES = ["got_it", "forgot"] as const;
export type ReviewOutcome = (typeof REVIEW_OUTCOMES)[number];

export const FLASHCARD_MIN_ITERATIONS = 1;
export const FLASHCARD_MAX_ITERATIONS = 100;
export const FLASHCARD_DEFAULT_ITERATIONS = 5;

export interface Flashcard {
  id: string;
  front: string;
  back: string;
  tags: string[];
  iteration: number;
  max_iterations: number;
  next_review_at: string | null;
  last_reviewed_at: string | null;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface FlashcardListResponse {
  items: Flashcard[];
  next_cursor: string | null;
  /** Every card matching the filters, not just this page. */
  total: number;
}

export interface FlashcardDueResponse {
  items: Flashcard[];
  total: number;
}

export interface FlashcardCreateInput {
  front: string;
  back: string;
  max_iterations?: number;
  tags?: string[];
}

export interface FlashcardUpdateInput {
  front?: string;
  back?: string;
  max_iterations?: number;
  tags?: string[];
}

export interface DailyTagStats {
  date: string;
  total_reviews: number;
  got_it_count: number;
  forgot_count: number;
  unique_cards: number;
}

export interface TagStats {
  tag: string;
  days: DailyTagStats[];
  total_reviews: number;
  got_it_count: number;
  streak: number;
}

export interface DailyStats {
  date: string;
  total_reviews: number;
  got_it_count: number;
  forgot_count: number;
}

/** Every review in the window counted once, whatever the card's tags. */
export interface OverallStats {
  days: DailyStats[];
  total_reviews: number;
  got_it_count: number;
  forgot_count: number;
  streak: number;
  /** Cards that reached their last step inside the window. */
  completed_count: number;
}

export interface FlashcardStatsResponse {
  tags: TagStats[];
  overall: OverallStats;
  window_days: number;
}

export interface FlashcardTagsResponse {
  tags: string[];
}

export interface GenerateAnswerInput {
  front: string;
}

export interface GenerateAnswerResponse {
  back: string;
}

export type ArchiveFilter = "active" | "archived" | "all";

export interface FlashcardListFilters {
  archived?: ArchiveFilter;
  tag?: string;
  /** Case-insensitive match on the front only. */
  q?: string;
}
