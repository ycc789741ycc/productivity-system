import type { TicketStatus } from "./types";

const CLASS: Record<TicketStatus, string> = {
  Open: "badge badge-open",
  Doing: "badge badge-doing",
  Done: "badge badge-done",
  Failed: "badge badge-failed",
};

interface Props {
  status: TicketStatus;
  /** `pill` is the larger, rounded variant used as a page-level status. */
  variant?: "badge" | "pill";
}

export function StatusBadge({ status, variant = "badge" }: Props) {
  const className = variant === "pill" ? `${CLASS[status]} status-pill` : CLASS[status];
  return (
    <span className={className} aria-label={`status ${status}`}>
      <span className={`status-dot status-dot-${status.toLowerCase()}`} aria-hidden="true" />
      {status}
    </span>
  );
}
