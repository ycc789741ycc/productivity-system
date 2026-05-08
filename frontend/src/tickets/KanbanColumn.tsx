import { useDroppable } from "@dnd-kit/core";

import { DraggableTicketCard } from "./DraggableTicketCard";
import type { Ticket, TicketStatus } from "./types";

interface Props {
  status: TicketStatus;
  tickets: Ticket[];
  /** When set, the column is a valid drop target for the active drag. When
   * `false`, the column dims to indicate the lifecycle disallows that move.
   * `null` means no active drag. */
  dropAllowed: boolean | null;
}

export function KanbanColumn({ status, tickets, dropAllowed }: Props) {
  const { isOver, setNodeRef } = useDroppable({
    id: status,
    data: { status },
    disabled: dropAllowed === false,
  });

  const dragging = dropAllowed !== null;
  const className = [
    "kanban-column",
    dragging && dropAllowed === true ? "is-target" : "",
    dragging && dropAllowed === false ? "is-blocked" : "",
    isOver && dropAllowed === true ? "is-over" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <section className={className} aria-label={`${status} (${tickets.length})`}>
      <header className="kanban-column-header">
        <h2>{status}</h2>
        <span className="kanban-column-count">{tickets.length}</span>
      </header>
      <ul ref={setNodeRef} className="kanban-column-body">
        {tickets.length === 0 ? (
          <li className="kanban-empty muted">No tickets</li>
        ) : (
          tickets.map((t) => <DraggableTicketCard key={t.id} ticket={t} />)
        )}
      </ul>
    </section>
  );
}
