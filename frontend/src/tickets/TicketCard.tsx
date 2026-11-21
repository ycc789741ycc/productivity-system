import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { formatShortDate, isPastDue } from "./dateUtils";
import { formatEstimate } from "./estimate";
import { PriorityBadge } from "./PriorityBadge";
import { isTerminal, type Ticket } from "./types";

export interface SubtaskProgress {
  done: number;
  total: number;
}

interface Props {
  ticket: Ticket;
  /** Title of the parent ticket, when it is in the loaded set. */
  parentTitle?: string | null;
  subtasks?: SubtaskProgress | null;
  now?: Date;
}

export function TicketCard({ ticket, parentTitle, subtasks, now = new Date() }: Props) {
  const overdue = isPastDue(ticket.due_at, isTerminal(ticket.status), now);
  return (
    <li className="ticket-card">
      <Link to={`/tickets/${ticket.id}`} className="ticket-card-link">
        {parentTitle ? <span className="ticket-card-parent">↳ {parentTitle}</span> : null}
        <h3 className="ticket-card-title">{ticket.title}</h3>
        {ticket.description ? <p className="ticket-card-desc">{ticket.description}</p> : null}
        <div className="ticket-card-meta">
          <PriorityBadge priority={ticket.priority} />
          {ticket.due_at ? (
            <span className={overdue ? "ticket-card-due is-overdue" : "ticket-card-due"}>
              <Icon name="clock" size={12} />
              {overdue ? "Overdue · " : "Due "}
              {formatShortDate(ticket.due_at)}
            </span>
          ) : null}
          {ticket.estimate_minutes !== null ? (
            <span className="estimate-badge" title="Estimate">
              {formatEstimate(ticket.estimate_minutes)}
            </span>
          ) : null}
          {subtasks && subtasks.total > 0 ? (
            <span className="ticket-card-kids">
              {subtasks.done} / {subtasks.total} subtasks
            </span>
          ) : null}
        </div>
      </Link>
    </li>
  );
}
