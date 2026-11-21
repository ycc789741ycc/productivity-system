import { fromDateInputValue, isPastDue, toDateInputValue } from "./dateUtils";
import { EstimatePicker } from "./EstimatePicker";
import { useUpdateTicket } from "./queries";
import {
  TICKET_PRIORITIES,
  isTerminal,
  type Ticket,
  type TicketPriority,
  type TicketUpdateInput,
} from "./types";

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

interface Props {
  ticket: Ticket;
  /** Tickets that may become the parent; the server still rejects cycles. */
  parentCandidates: readonly Ticket[];
}

/** The detail page's side panel: each field saves as soon as it changes. */
export function TicketProperties({ ticket, parentCandidates }: Props) {
  const update = useUpdateTicket(ticket.id);
  const overdue = isPastDue(ticket.due_at, isTerminal(ticket.status), new Date());
  const save = (input: TicketUpdateInput) => update.mutate(input);

  return (
    <div className="card props-panel">
      <label>
        <span>Priority</span>
        <select
          value={ticket.priority}
          onChange={(e) => save({ priority: e.target.value as TicketPriority })}
          disabled={update.isPending}
        >
          {TICKET_PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </label>
      <label>
        <span>Parent</span>
        <select
          value={ticket.parent_id ?? ""}
          onChange={(e) => save({ parent_id: e.target.value || null })}
          disabled={update.isPending}
        >
          <option value="">None (top-level)</option>
          {parentCandidates
            .filter((c) => c.id !== ticket.id)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
        </select>
      </label>
      <div className="props-dates">
        <label>
          <span>Start</span>
          <input
            type="date"
            value={toDateInputValue(ticket.start_at)}
            onChange={(e) => {
              const iso = fromDateInputValue(e.target.value);
              // Start is required; ignore the browser's "clear" action.
              if (iso) save({ start_at: iso });
            }}
            disabled={update.isPending}
          />
        </label>
        <label className={overdue ? "is-overdue" : undefined}>
          <span>{overdue ? "Due · overdue" : "Due"}</span>
          <input
            type="date"
            value={toDateInputValue(ticket.due_at)}
            onChange={(e) => save({ due_at: fromDateInputValue(e.target.value) })}
            disabled={update.isPending}
            aria-invalid={overdue || undefined}
          />
        </label>
      </div>
      <EstimatePicker
        value={ticket.estimate_minutes}
        onChange={(minutes) => save({ estimate_minutes: minutes })}
        disabled={update.isPending}
      />
      {update.error ? (
        <p role="alert" className="error">
          {update.error.detail ?? "Could not save."}
        </p>
      ) : null}
      <dl className="props">
        <dt>Created</dt>
        <dd>{formatDateTime(ticket.created_at)}</dd>
        <dt>Updated</dt>
        <dd>{formatDateTime(ticket.updated_at)}</dd>
        <dt>Resolved</dt>
        <dd>{ticket.resolved_at ? formatDateTime(ticket.resolved_at) : "—"}</dd>
      </dl>
    </div>
  );
}
