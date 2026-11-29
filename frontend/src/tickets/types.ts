export const TICKET_STATUSES = ["Open", "Doing", "Done", "Failed"] as const;
export type TicketStatus = (typeof TICKET_STATUSES)[number];

export const TICKET_PRIORITIES = ["Low", "Medium", "High"] as const;
export type TicketPriority = (typeof TICKET_PRIORITIES)[number];

export interface Ticket {
  id: string;
  title: string;
  description: string | null;
  status: TicketStatus;
  priority: TicketPriority;
  parent_id: string | null;
  start_at: string;
  due_at: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  archived_at: string | null;
  /** One of ESTIMATE_MINUTES, or null when not estimated. */
  estimate_minutes: number | null;
  /** The sprint it is planned into; null = in the backlog (ADR 0008). */
  sprint_id: string | null;
  /** Order in the backlog and in a sprint; lower comes first. */
  rank: number;
  comment_count: number;
}

export interface TicketAncestor {
  id: string;
  title: string;
  status: TicketStatus;
}

/** What `GET /tickets/{id}` returns: the ticket plus its parent chain. */
export interface TicketDetail extends Ticket {
  /** Root first, the direct parent last; empty for a root ticket. */
  ancestors: TicketAncestor[];
}

export interface TicketComment {
  id: string;
  ticket_id: string;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface TicketCommentListResponse {
  /** Newest first. */
  items: TicketComment[];
}

export interface TicketListResponse {
  items: Ticket[];
  next_cursor: string | null;
  /** Every ticket matching the filters, not just this page. */
  total: number;
}

export type TicketEventKind = "created" | "status_changed" | "updated" | "archived" | "unarchived";

export interface TicketFieldChange {
  /** Null for title/description, whose text history doesn't keep. */
  from: string | null;
  to: string | null;
}

export interface TicketEvent {
  id: string;
  kind: TicketEventKind;
  from_status: TicketStatus | null;
  to_status: TicketStatus | null;
  changes: Record<string, TicketFieldChange> | null;
  created_at: string;
}

export interface TicketEventListResponse {
  items: TicketEvent[];
}

export interface TicketCreateInput {
  title: string;
  description?: string | null;
  priority?: TicketPriority;
  parent_id?: string | null;
  start_at?: string;
  due_at?: string | null;
  estimate_minutes?: number | null;
}

export interface TicketUpdateInput {
  title?: string;
  description?: string | null;
  priority?: TicketPriority;
  parent_id?: string | null;
  start_at?: string;
  due_at?: string | null;
  estimate_minutes?: number | null;
}

export type ArchiveFilter = "active" | "archived" | "all";

/** "due": open work by due date, then Done/Failed newest first (one page). */
export type TicketSort = "newest" | "due";

export interface TicketListFilters {
  status?: TicketStatus;
  priority?: TicketPriority;
  archived?: ArchiveFilter;
  /** Case-insensitive match on title or description. */
  q?: string;
  sort?: TicketSort;
  /** Only tickets planned into this sprint (ADR 0008). */
  sprint_id?: string;
}

const TERMINAL: ReadonlySet<TicketStatus> = new Set<TicketStatus>(["Done", "Failed"]);

const ALLOWED: Readonly<Record<TicketStatus, ReadonlySet<TicketStatus>>> = {
  Open: new Set<TicketStatus>(["Doing", "Failed"]),
  Doing: new Set<TicketStatus>(["Done", "Failed", "Open"]),
  Done: new Set<TicketStatus>(["Open"]),
  Failed: new Set<TicketStatus>(["Open"]),
};

export function isTerminal(status: TicketStatus): boolean {
  return TERMINAL.has(status);
}

export function allowedTransitions(from: TicketStatus): TicketStatus[] {
  return TICKET_STATUSES.filter((s) => ALLOWED[from].has(s));
}
