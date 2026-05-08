import { useTransitionTicket } from "./queries";
import { allowedTransitions, type Ticket } from "./types";

export function StatusActions({ ticket }: { ticket: Ticket }) {
  const transition = useTransitionTicket(ticket.id);
  const targets = allowedTransitions(ticket.status);

  if (targets.length === 0) return null;

  return (
    <div className="status-actions">
      <span className="muted">Move to:</span>
      {targets.map((s) => (
        <button
          key={s}
          type="button"
          className="secondary"
          onClick={() => transition.mutate(s)}
          disabled={transition.isPending}
        >
          {s}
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
