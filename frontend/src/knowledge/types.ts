import type { TicketStatus } from "../tickets/types";

export type MaterialOrigin = "ChatGPT" | "Owner";
export type ReadState = "unread" | "read" | "updated";
export type ReadFilter = "unread" | "read";

export interface Source {
  url: string;
  title: string | null;
}

export interface MaterialSummary {
  id: string;
  title: string;
  excerpt: string | null;
  origin: MaterialOrigin;
  tags: string[];
  sources: Source[];
  read_state: ReadState;
  read_at: string | null;
  ticket_count: number;
  skill_count: number;
  created_at: string;
  updated_at: string;
}

export interface MaterialListResponse {
  items: MaterialSummary[];
  total: number;
}

export interface Section {
  slug: string;
  title: string;
}

export interface LinkedTicket {
  id: string;
  title: string;
  status: TicketStatus;
  linked_by: MaterialOrigin;
}

export interface LinkedSkill {
  id: string;
  title: string;
  learning_goal_id: string;
  goal_title: string;
}

export interface CitingQuestion {
  learning_skill_id: string;
  skill_title: string;
  question_number: number;
  section: string | null;
  section_title: string | null;
}

/** What a material was created for; deleting that deletes it, unless it is used elsewhere. */
export interface CreatedFor {
  kind: "ticket" | "goal";
  id: string;
  title: string;
}

export interface Material extends MaterialSummary {
  created_for: CreatedFor | null;
  body: string | null;
  body_updated_at: string;
  sections: Section[];
  tickets: LinkedTicket[];
  skills: LinkedSkill[];
  citations: CitingQuestion[];
}

export interface TicketMaterial {
  id: string;
  title: string;
  origin: MaterialOrigin;
  tags: string[];
  read_state: ReadState;
  linked_from: "ticket" | "ancestor";
  ancestor_ticket_id: string | null;
  ancestor_title: string | null;
}

export interface TicketMaterialListResponse {
  items: TicketMaterial[];
}

/** What a test question draws on, snapshotted when the test was written. */
export interface Citation {
  material_id: string;
  material_title: string;
  section: string | null;
  section_title: string | null;
  excerpt: string | null;
}

export interface MaterialFilters {
  read?: ReadFilter;
  tag?: string;
  q?: string;
  /** A project: the ticket and its subtasks. */
  ticket_id?: string;
  learning_goal_id?: string;
  learning_skill_id?: string;
  limit?: number;
  offset?: number;
}

export interface MaterialInput {
  title: string;
  body: string | null;
  sources: { url: string; title?: string | null }[];
  tags: string[];
  /** The first is the ticket it is created for. Only on create. */
  ticket_ids?: string[];
}

export type MaterialUpdate = Partial<Omit<MaterialInput, "ticket_ids">> & {
  /** The updated_at the edit started from; refused (409) if it changed since. */
  expected_updated_at?: string;
};
