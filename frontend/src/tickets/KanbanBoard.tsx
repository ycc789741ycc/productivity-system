import {
  DndContext,
  PointerSensor,
  type DragEndEvent,
  type DragStartEvent,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { useMemo, useState } from "react";

import { ApiError } from "../api/client";
import { KanbanColumn } from "./KanbanColumn";
import type { ListQuery } from "./queries";
import { useBoardTransitionTicket, useTicketList } from "./queries";
import { TICKET_STATUSES, allowedTransitions, type Ticket, type TicketStatus } from "./types";

const BOARD_LIMIT = 100;

interface Props {
  query: Omit<ListQuery, "limit" | "cursor">;
}

function isTicketStatus(value: unknown): value is TicketStatus {
  return typeof value === "string" && (TICKET_STATUSES as readonly string[]).includes(value);
}

export function KanbanBoard({ query }: Props) {
  const fullQuery: ListQuery = { ...query, limit: BOARD_LIMIT };
  const tickets = useTicketList(fullQuery);
  const transition = useBoardTransitionTicket(fullQuery);

  const [active, setActive] = useState<Ticket | null>(null);
  const [transitionError, setTransitionError] = useState<string | null>(null);

  // 8px activation distance prevents drag from triggering on a click that
  // navigates to the ticket detail.
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 8 } }));

  const grouped = useMemo(() => {
    const buckets: Record<TicketStatus, Ticket[]> = {
      Open: [],
      Doing: [],
      Done: [],
      Failed: [],
    };
    if (tickets.data) {
      for (const t of tickets.data.items) {
        buckets[t.status].push(t);
      }
    }
    return buckets;
  }, [tickets.data]);

  const allowedSet = useMemo(
    () => (active ? new Set(allowedTransitions(active.status)) : null),
    [active],
  );

  const onDragStart = (e: DragStartEvent) => {
    const t = (e.active.data.current as { ticket?: Ticket } | undefined)?.ticket;
    setActive(t ?? null);
    setTransitionError(null);
  };

  const onDragEnd = (e: DragEndEvent) => {
    const dragged = active;
    setActive(null);
    if (!dragged || !e.over) return;

    const target = e.over.id;
    if (!isTicketStatus(target)) return;
    if (target === dragged.status) return;
    if (!allowedTransitions(dragged.status).includes(target)) return;

    transition.mutate(
      { id: dragged.id, status: target },
      {
        onError: (err) => {
          setTransitionError(
            err instanceof ApiError && err.detail ? err.detail : "Could not change status.",
          );
        },
      },
    );
  };

  const onDragCancel = () => {
    setActive(null);
  };

  if (tickets.isPending) {
    return <p className="loading">Loading…</p>;
  }
  if (tickets.error) {
    return (
      <p role="alert" className="error">
        {tickets.error.detail ?? "Could not load tickets."}
      </p>
    );
  }

  return (
    <>
      {transitionError ? (
        <p role="alert" className="error">
          {transitionError}
        </p>
      ) : null}
      <DndContext
        sensors={sensors}
        onDragStart={onDragStart}
        onDragEnd={onDragEnd}
        onDragCancel={onDragCancel}
      >
        <div className="kanban-board" role="grid" aria-label="Tickets by status">
          {TICKET_STATUSES.map((status) => {
            const dropAllowed: boolean | null =
              active === null
                ? null
                : status === active.status
                  ? false
                  : (allowedSet?.has(status) ?? false);
            return (
              <KanbanColumn
                key={status}
                status={status}
                tickets={grouped[status]}
                dropAllowed={dropAllowed}
              />
            );
          })}
        </div>
      </DndContext>
      {tickets.data?.next_cursor ? (
        <p className="muted kanban-truncated">
          Showing the {BOARD_LIMIT} most recent tickets. Older tickets are not displayed.
        </p>
      ) : null}
    </>
  );
}
