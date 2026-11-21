import type { SubtaskProgress } from "./TicketCard";
import { isTerminal, type Ticket } from "./types";

export interface HierarchySummary {
  /** Ticket id → its parent's title, for parents present in the set. */
  parentTitles: Map<string, string>;
  /** Ticket id → resolved/total counts of its direct children. */
  subtasks: Map<string, SubtaskProgress>;
}

/**
 * Derive card-level hierarchy hints from a loaded page of tickets. Only
 * relationships inside `tickets` are visible: a parent outside the page
 * yields no title, and children outside it aren't counted.
 */
export function summarizeHierarchy(tickets: readonly Ticket[]): HierarchySummary {
  const titles = new Map(tickets.map((t) => [t.id, t.title]));
  const parentTitles = new Map<string, string>();
  const subtasks = new Map<string, SubtaskProgress>();
  for (const t of tickets) {
    if (!t.parent_id) continue;
    const parentTitle = titles.get(t.parent_id);
    if (parentTitle === undefined) continue;
    parentTitles.set(t.id, parentTitle);
    const progress = subtasks.get(t.parent_id) ?? { done: 0, total: 0 };
    progress.total += 1;
    if (isTerminal(t.status)) progress.done += 1;
    subtasks.set(t.parent_id, progress);
  }
  return { parentTitles, subtasks };
}
