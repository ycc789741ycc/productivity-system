import { useDraggable } from "@dnd-kit/core";
import type { CSSProperties } from "react";

import { TicketCard, type SubtaskProgress } from "./TicketCard";
import type { Ticket } from "./types";

interface Props {
  ticket: Ticket;
  parentTitle?: string | null;
  subtasks?: SubtaskProgress | null;
}

export function DraggableTicketCard({ ticket, parentTitle, subtasks }: Props) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: ticket.id,
    data: { ticket },
  });

  const style: CSSProperties = {
    transform: transform ? `translate3d(${transform.x}px, ${transform.y}px, 0)` : undefined,
    opacity: isDragging ? 0.4 : 1,
    cursor: isDragging ? "grabbing" : "grab",
    touchAction: "none",
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      {...attributes}
      {...listeners}
      className="draggable-card"
      aria-roledescription="draggable ticket"
    >
      <TicketCard ticket={ticket} parentTitle={parentTitle} subtasks={subtasks} />
    </div>
  );
}
