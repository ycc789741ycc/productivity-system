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
}

export interface TicketListResponse {
  items: Ticket[];
  next_cursor: string | null;
}

export interface TicketCreateInput {
  title: string;
  description?: string | null;
  priority?: TicketPriority;
  parent_id?: string | null;
  start_at?: string;
  due_at?: string | null;
}

export interface TicketUpdateInput {
  title?: string;
  description?: string | null;
  priority?: TicketPriority;
  parent_id?: string | null;
  start_at?: string;
  due_at?: string | null;
}

export type ArchiveFilter = "active" | "archived" | "all";

export interface TicketListFilters {
  status?: TicketStatus;
  priority?: TicketPriority;
  archived?: ArchiveFilter;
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
