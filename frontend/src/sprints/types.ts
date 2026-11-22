import type { Ticket, TicketPriority } from "../tickets";

/** Mirrors the backend's sprint schemas (ADR 0008). Hours are estimated hours. */
export type SprintStatus = "Planned" | "Active" | "Closed";

export interface Sprint {
  id: string;
  number: number;
  goal: string | null;
  status: SprintStatus;
  start_at: string;
  /** Exclusive: the first moment after the sprint. */
  end_at: string;
  /** Snapshots: forecast and committed at start, done at close. */
  forecast_hours: number | null;
  committed_hours: number | null;
  done_hours: number | null;
  capacity_adjustment_hours: number | null;
  capacity_adjustment_note: string | null;
  started_at: string | null;
  closed_at: string | null;
  /** Live, over the sprint's leaf tickets. */
  ticket_count: number;
  open_ticket_count: number;
  unestimated_count: number;
  scope_hours: number;
  done_now_hours: number;
}

export type ForecastBasis = "history" | "capacity" | "none";

export interface Forecast {
  sprint_weeks: number;
  basis: ForecastBasis;
  closed_sprint_count: number;
  velocity_hours: number | null;
  low_hours: number | null;
  high_hours: number | null;
  adjustment_hours: number;
  forecast_hours: number | null;
}

export interface SprintOverview {
  active: Sprint | null;
  planned: Sprint | null;
  sprint_length_weeks: number;
  weekly_capacity_hours: number | null;
  /** For the planned sprint, or the next one when none is planned. */
  forecast: Forecast;
  /** Up to eight closed sprints and the active one, oldest first. */
  history: Sprint[];
}

export interface BacklogTicket extends Ticket {
  parent_title: string | null;
  /** In a sprint list: came over unfinished from a closed sprint. */
  is_carried_over: boolean;
}

export interface BacklogResponse {
  items: BacklogTicket[];
  total_hours: number;
  unestimated_count: number;
}

export interface SprintCloseResult {
  closed: Sprint;
  next: Sprint;
  moved_ticket_count: number;
}

export interface ProposalNewTicket {
  title: string;
  description: string | null;
  priority: TicketPriority;
  due_at: string | null;
  estimate_minutes: number | null;
}

export interface ProposalEntry {
  ticket_id: string | null;
  new_ticket: ProposalNewTicket | null;
  is_in_sprint: boolean;
  reasons: string[];
  /** The ticket as it is now; null for a new ticket or a deleted one. */
  ticket: BacklogTicket | null;
  is_missing: boolean;
}

export interface Proposal {
  id: string;
  sprint_id: string;
  status: "Pending" | "Applied" | "Dismissed";
  summary: string | null;
  capacity_adjustment_hours: number | null;
  capacity_adjustment_note: string | null;
  entries: ProposalEntry[];
  created_at: string;
  resolved_at: string | null;
}

export interface ProposalApplyInput {
  is_adjustment_accepted: boolean;
  accepted_entries: number[];
}

export interface ProposalApplyResult {
  proposal: Proposal;
  created_ticket_ids: string[];
  skipped_entries: number[];
}

export interface SprintUpdateInput {
  goal?: string | null;
  capacity_adjustment_minutes?: number | null;
  capacity_adjustment_note?: string | null;
}
