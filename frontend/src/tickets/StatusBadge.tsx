import type { TicketStatus } from "./types";

const CLASS: Record<TicketStatus, string> = {
  Open: "badge badge-open",
  Doing: "badge badge-doing",
  Done: "badge badge-done",
  Failed: "badge badge-failed",
};

export function StatusBadge({ status }: { status: TicketStatus }) {
  return (
    <span className={CLASS[status]} aria-label={`status ${status}`}>
      {status}
    </span>
  );
}
