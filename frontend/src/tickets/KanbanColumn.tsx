import { useDroppable } from "@dnd-kit/core";

import { Icon } from "../Icon";
import { DraggableTicketCard } from "./DraggableTicketCard";
import { formatHours, getEstimatedHours } from "./estimate";
import type { SubtaskProgress } from "./TicketCard";
import type { Ticket, TicketStatus } from "./types";

interface Props {
  status: TicketStatus;
  tickets: Ticket[];
  /** When set, the column is a valid drop target for the active drag. When
   * `false`, the column dims to indicate the lifecycle disallows that move.
   * `null` means no active drag. */
  dropAllowed: boolean | null;
  parentTitles: ReadonlyMap<string, string>;
  subtasks: ReadonlyMap<string, SubtaskProgress>;
  onAdd?: () => void;
}

const HINTS: Partial<Record<TicketStatus, string>> = {
  Done: "Done tickets move to Archive after a week.",
};

export function KanbanColumn({
  status,
  tickets,
  dropAllowed,
  parentTitles,
  subtasks,
  onAdd,
}: Props) {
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
  const hint = HINTS[status];
  const hours = getEstimatedHours(tickets);

  return (
    <section className={className} aria-label={`${status} (${tickets.length})`}>
      <header className="kanban-column-header">
        <span className={`status-dot status-dot-${status.toLowerCase()}`} aria-hidden="true" />
        <h2>{status}</h2>
        <span className="kanban-column-count">{tickets.length}</span>
        {hours > 0 ? (
          <span className="kanban-column-hours" title="Estimated hours in this column">
            {formatHours(hours)}
          </span>
        ) : null}
        {onAdd ? (
          <button
            type="button"
            className="ghost icon-button kanban-column-add"
            onClick={onAdd}
            aria-label={`Add ticket to ${status}`}
            title="New ticket"
          >
            <Icon name="plus" />
          </button>
        ) : null}
      </header>
      <ul ref={setNodeRef} className="kanban-column-body">
        {tickets.length === 0 ? (
          <li className="kanban-empty muted">No tickets</li>
        ) : (
          tickets.map((t) => (
            <DraggableTicketCard
              key={t.id}
              ticket={t}
              parentTitle={t.parent_id ? parentTitles.get(t.parent_id) : null}
              subtasks={subtasks.get(t.id)}
            />
          ))
        )}
      </ul>
      {hint && tickets.length > 0 ? <p className="kanban-column-hint">{hint}</p> : null}
    </section>
  );
}
