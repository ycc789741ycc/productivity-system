import type { TicketComment, TicketEvent } from "./types";

export type ActivityFilter = "all" | "comments" | "history";

export type ActivityItem =
  | { kind: "comment"; id: string; at: string; comment: TicketComment }
  | { kind: "event"; id: string; at: string; event: TicketEvent };

/** Comments and history merged into one stream, newest first. */
export function getActivityItems(
  comments: readonly TicketComment[],
  events: readonly TicketEvent[],
  filter: ActivityFilter,
): ActivityItem[] {
  const items: ActivityItem[] = [];
  if (filter !== "history") {
    for (const c of comments) {
      items.push({ kind: "comment", id: `c-${c.id}`, at: c.created_at, comment: c });
    }
  }
  if (filter !== "comments") {
    for (const e of events)
      items.push({ kind: "event", id: `e-${e.id}`, at: e.created_at, event: e });
  }
  // ISO-8601 UTC strings from the API compare correctly as numbers of ms;
  // parse them so offsets like +00:00 and Z sort together.
  return items.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

/** True once a comment was changed after it was posted. */
export function isEdited(comment: TicketComment): boolean {
  return Date.parse(comment.updated_at) > Date.parse(comment.created_at);
}
