import { GanttChart } from "./GanttChart";
import { STATUS_COLORS } from "./ganttColors";
import { useTicketList } from "./queries";
import { TICKET_STATUSES, type TicketListFilters } from "./types";

interface Props {
  filters: TicketListFilters;
  pxPerDay?: number;
  todayRequest?: number;
}

const GANTT_LIMIT = 100;

export function GanttView({ filters, pxPerDay, todayRequest }: Props) {
  const tickets = useTicketList({ ...filters, limit: GANTT_LIMIT });

  if (tickets.isPending) return <p className="loading">Loading…</p>;
  if (tickets.error) {
    return (
      <p role="alert" className="error">
        {tickets.error.detail ?? "Could not load tickets."}
      </p>
    );
  }

  return (
    <>
      <GanttChart tickets={tickets.data.items} pxPerDay={pxPerDay} todayRequest={todayRequest} />
      <div className="legend" aria-label="Legend">
        {TICKET_STATUSES.map((s) => (
          <span key={s} className="legend-item">
            <span
              className="legend-swatch"
              aria-hidden="true"
              style={{ background: STATUS_COLORS[s].bar, borderColor: STATUS_COLORS[s].stroke }}
            />
            {s}
          </span>
        ))}
      </div>
      {tickets.data.next_cursor ? (
        <p className="muted kanban-truncated">
          Showing the {GANTT_LIMIT} most recent tickets. Older items are not displayed.
        </p>
      ) : null}
    </>
  );
}
