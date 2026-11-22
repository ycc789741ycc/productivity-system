import type { SubtaskProgress } from "./TicketCard";
import { isTerminal, type Ticket } from "./types";

export interface HierarchySummary {
  /** Ticket id → its ancestors' titles, root first and the direct parent
   * last, for the part of the chain present in the set. */
  lineages: Map<string, string[]>;
  /** Ticket id → resolved/total counts of its direct children. */
  subtasks: Map<string, SubtaskProgress>;
}

/**
 * Derive card-level hierarchy hints from a loaded page of tickets. Only
 * relationships inside `tickets` are visible: the chain stops at the first
 * parent outside the page, and children outside it aren't counted.
 */
export function summarizeHierarchy(tickets: readonly Ticket[]): HierarchySummary {
  const byId = new Map(tickets.map((t) => [t.id, t]));
  const lineages = new Map<string, string[]>();
  const subtasks = new Map<string, SubtaskProgress>();
  for (const t of tickets) {
    const chain: string[] = [];
    const seen = new Set<string>([t.id]);
    let parent = t.parent_id ? byId.get(t.parent_id) : undefined;
    // `seen` stops the walk if a cycle ever reached the client.
    while (parent && !seen.has(parent.id)) {
      chain.unshift(parent.title);
      seen.add(parent.id);
      parent = parent.parent_id ? byId.get(parent.parent_id) : undefined;
    }
    if (chain.length > 0) lineages.set(t.id, chain);

    if (!t.parent_id || !byId.has(t.parent_id)) continue;
    const progress = subtasks.get(t.parent_id) ?? { done: 0, total: 0 };
    progress.total += 1;
    if (isTerminal(t.status)) progress.done += 1;
    subtasks.set(t.parent_id, progress);
  }
  return { lineages, subtasks };
}

/** "Root › Parent", or "Root › … › Parent" when there is more in between. */
export function formatLineage(titles: readonly string[]): string {
  if (titles.length <= 2) return titles.join(" › ");
  return `${titles[0]} › … › ${titles[titles.length - 1]}`;
}
