import { Link } from "react-router-dom";

import { PriorityBadge } from "./PriorityBadge";
import { StatusBadge } from "./StatusBadge";
import type { Ticket } from "./types";

export function TicketCard({ ticket }: { ticket: Ticket }) {
  return (
    <li className="ticket-card">
      <Link to={`/tickets/${ticket.id}`} className="ticket-card-link">
        <div className="ticket-card-header">
          <h3>{ticket.title}</h3>
          <div className="ticket-card-badges">
            <StatusBadge status={ticket.status} />
            <PriorityBadge priority={ticket.priority} />
          </div>
        </div>
        {ticket.description ? (
          <p className="ticket-card-desc">{ticket.description}</p>
        ) : (
          <p className="ticket-card-desc muted">No description</p>
        )}
        <div className="ticket-card-meta muted">
          Updated {new Date(ticket.updated_at).toLocaleString()}
        </div>
      </Link>
    </li>
  );
}
