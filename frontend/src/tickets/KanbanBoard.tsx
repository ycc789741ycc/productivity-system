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
import { summarizeHierarchy } from "./hierarchy";
import { KanbanColumn } from "./KanbanColumn";
import type { ListQuery } from "./queries";
import { useBoardTransitionTicket, useTicketList } from "./queries";
import { TICKET_STATUSES, allowedTransitions, type Ticket, type TicketStatus } from "./types";

const BOARD_LIMIT = 100;

interface Props {
  query: Omit<ListQuery, "limit" | "cursor">;
  /** Shown as a "+" on the Open column; new tickets always start Open. */
  onAddTicket?: () => void;
}

function isTicketStatus(value: unknown): value is TicketStatus {
  return typeof value === "string" && (TICKET_STATUSES as readonly string[]).includes(value);
}

/**
 * dnd-kit doesn't suppress the browser's trailing click after a drop —
 * which lands on the card's <Link> and would otherwise navigate to the
 * ticket detail page. We register a one-shot capture-phase listener on
 * the window that swallows the very next click, then removes itself.
 *
 * Using ``window`` + ``capture: true`` runs the handler BEFORE React's
 * root-level dispatcher, so the Link's onClick (which calls navigate())
 * is never invoked. ``stopImmediatePropagation`` prevents any other
 * window-level listener from observing the eaten event. A short
 * watchdog timeout removes the listener if no click ever arrives, so a
 * later intentional click is unaffected.
 */
function swallowNextClick(): void {
  let removed = false;
  const remove = (): void => {
    if (removed) return;
    removed = true;
    window.removeEventListener("click", swallow, true);
  };
  function swallow(e: Event): void {
    e.preventDefault();
    e.stopPropagation();
    e.stopImmediatePropagation();
    remove();
  }
  window.addEventListener("click", swallow, true);
  window.setTimeout(remove, 250);
}

export function KanbanBoard({ query, onAddTicket }: Props) {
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

  const hierarchy = useMemo(() => summarizeHierarchy(tickets.data?.items ?? []), [tickets.data]);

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
    // The browser fires a trailing click on whatever was under the
    // pointer at release; swallow it before it reaches the card's Link.
    swallowNextClick();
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
    swallowNextClick();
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
        <div className="kanban-scroll">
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
                  parentTitles={hierarchy.parentTitles}
                  subtasks={hierarchy.subtasks}
                  onAdd={status === "Open" ? onAddTicket : undefined}
                />
              );
            })}
          </div>
        </div>
      </DndContext>
      {tickets.data && tickets.data.total > tickets.data.items.length ? (
        <p className="muted kanban-truncated">
          {query.sort === "due"
            ? `Showing the ${BOARD_LIMIT} most urgent tickets. Later ones are not displayed.`
            : `Showing the ${BOARD_LIMIT} most recent tickets. Older tickets are not displayed.`}
        </p>
      ) : null}
    </>
  );
}
