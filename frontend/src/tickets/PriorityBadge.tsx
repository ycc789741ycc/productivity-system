import type { TicketPriority } from "./types";

const CLASS: Record<TicketPriority, string> = {
  Low: "badge badge-priority-low",
  Medium: "badge badge-priority-medium",
  High: "badge badge-priority-high",
};

export function PriorityBadge({ priority }: { priority: TicketPriority }) {
  return (
    <span className={CLASS[priority]} aria-label={`priority ${priority}`}>
      {priority}
    </span>
  );
}
