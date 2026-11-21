import { useTransitionTicket } from "./queries";
import { allowedTransitions, type Ticket, type TicketStatus } from "./types";

/** Verb-style labels, so a button reads as the move rather than the target. */
function labelFor(from: TicketStatus, to: TicketStatus): string {
  if (to === "Open") return from === "Doing" ? "Back to Open" : "Reopen";
  if (to === "Doing") return "Start";
  if (to === "Done") return "Mark done";
  return "Mark failed";
}

export function StatusActions({ ticket }: { ticket: Ticket }) {
  const transition = useTransitionTicket(ticket.id);
  const targets = allowedTransitions(ticket.status);

  if (targets.length === 0) return null;

  return (
    <div className="status-actions" role="group" aria-label="Change status">
      <span className="status-actions-label">Move to</span>
      {targets.map((s) => (
        <button
          key={s}
          type="button"
          className={s === "Failed" ? "danger" : "secondary"}
          onClick={() => transition.mutate(s)}
          disabled={transition.isPending}
          title={`Move to ${s}`}
        >
          {labelFor(ticket.status, s)}
        </button>
      ))}
      {transition.error ? (
        <p role="alert" className="error">
          {transition.error.detail ?? "Transition failed."}
        </p>
      ) : null}
    </div>
  );
}
