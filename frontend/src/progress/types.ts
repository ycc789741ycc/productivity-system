import type { TicketPriority, TicketStatus } from "../tickets";

/** Mirrors the backend's TicketStatsResponse. Hours are estimated hours. */
export interface PeriodSummary {
  done_count: number;
  failed_count: number;
  done_hours: number;
  failed_hours: number;
  /** Done ÷ (Done + Failed); null when nothing was resolved. */
  completion_rate: number | null;
  due_count: number;
  on_time_count: number;
  median_cycle_hours: number | null;
}

export interface PlanBreakdown {
  planned_count: number;
  planned_hours: number;
  estimated_count: number;
  done_count: number;
  done_hours: number;
  failed_count: number;
  failed_hours: number;
  carried_count: number;
  carried_hours: number;
  unplanned_done_count: number;
  unplanned_done_hours: number;
}

export interface PriorityBreakdown {
  priority: TicketPriority;
  planned_count: number;
  done_count: number;
  planned_hours: number;
  done_hours: number;
}

export interface DayBucket {
  start: string;
  done_count: number;
  failed_count: number;
  done_hours: number;
  failed_hours: number;
}

export interface WeekBucket {
  start: string;
  done_count: number;
  done_hours: number;
  is_complete: boolean;
}

export interface AttentionItem {
  ticket_id: string;
  title: string;
  status: TicketStatus;
  priority: TicketPriority;
  estimate_minutes: number | null;
  reason: "overdue" | "stuck";
  since: string;
}

export interface GoalProgress {
  ticket_id: string;
  title: string;
  children_count: number;
  children_done_count: number;
  children_hours: number;
  children_done_hours: number;
  done_in_period_count: number;
}

export interface TicketStats {
  period: { start: string; end: string };
  weekly_capacity_hours: number | null;
  period_capacity_hours: number | null;
  current: PeriodSummary;
  previous: PeriodSummary;
  plan: PlanBreakdown;
  by_priority: PriorityBreakdown[];
  days: DayBucket[];
  weeks: WeekBucket[];
  velocity_hours: number | null;
  attention: AttentionItem[];
  goals: GoalProgress[];
}

export type ProgressUnit = "tickets" | "hours";
export type PeriodKind = "week" | "month";
