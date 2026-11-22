import { formatShortDate } from "./dateUtils";
import { formatEstimate } from "./estimate";
import type { TicketEvent, TicketFieldChange } from "./types";

function describeChange(
  field: string,
  change: TicketFieldChange,
  titles: ReadonlyMap<string, string>,
): string {
  switch (field) {
    case "title":
      return "Renamed";
    case "description":
      return "Description edited";
    case "priority":
      return `Priority ${change.from ?? "—"} → ${change.to ?? "—"}`;
    case "start_at":
      return change.to ? `Start date set to ${formatShortDate(change.to)}` : "Start date cleared";
    case "due_at":
      return change.to ? `Due date set to ${formatShortDate(change.to)}` : "Due date cleared";
    case "estimate_minutes":
      return change.to
        ? `Estimate set to ${formatEstimate(Number(change.to))}`
        : "Estimate cleared";
    case "sprint_id":
      return change.to ? "Planned into a sprint" : "Moved back to the backlog";
    case "parent_id":
      return change.to
        ? `Moved under ${titles.get(change.to) ?? "another ticket"}`
        : "Made a top-level ticket";
    default:
      return `${field} changed`;
  }
}

/**
 * One line of history text for an event. `titles` resolves parent ids to
 * titles; a parent that isn't loaded reads as "another ticket".
 */
export function describeTicketEvent(
  event: TicketEvent,
  titles: ReadonlyMap<string, string>,
): string {
  switch (event.kind) {
    case "created": {
      const parentId = event.changes?.parent_id?.to;
      return parentId ? `Created under ${titles.get(parentId) ?? "another ticket"}` : "Created";
    }
    case "status_changed":
      return `Moved ${event.from_status ?? "—"} → ${event.to_status ?? "—"}`;
    case "archived":
      return "Archived";
    case "unarchived":
      return "Unarchived";
    case "updated":
      return Object.entries(event.changes ?? {})
        .map(([field, change]) => describeChange(field, change, titles))
        .join(" · ");
  }
}
