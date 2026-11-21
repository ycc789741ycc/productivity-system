/** Helpers for the date inputs on create/edit forms. The backend stores
 * timestamps with timezone; the form uses `<input type="date">` (YYYY-MM-DD)
 * which we anchor to UTC midnight on the way in/out. */

export function toDateInputValue(iso: string | null | undefined): string {
  if (!iso) return "";
  // Take the YYYY-MM-DD prefix of the ISO string. Avoids local-timezone drift.
  return iso.slice(0, 10);
}

export function fromDateInputValue(value: string): string | null {
  if (!value) return null;
  // YYYY-MM-DD → ISO at UTC midnight. Backend parses as TZ-aware datetime.
  return `${value}T00:00:00Z`;
}

/** "Nov 28" in UTC, matching how the form anchors dates to UTC midnight. */
export function formatShortDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

/** True when an unresolved ticket's due date is before `now`. */
export function isPastDue(dueAt: string | null, isResolved: boolean, now: Date): boolean {
  if (!dueAt || isResolved) return false;
  const due = Date.parse(dueAt);
  return !Number.isNaN(due) && due < now.getTime();
}

const DAY_MS = 86_400_000;

/** Unresolved tickets due within the next `days` days, overdue ones included. */
export function countDueWithin(
  tickets: readonly { due_at: string | null; resolved_at: string | null }[],
  days: number,
  now: Date,
): number {
  const limit = now.getTime() + days * DAY_MS;
  return tickets.filter((t) => {
    if (!t.due_at || t.resolved_at) return false;
    const due = Date.parse(t.due_at);
    return !Number.isNaN(due) && due <= limit;
  }).length;
}
