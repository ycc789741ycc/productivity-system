import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { getPlainText } from "../markdown";
import { formatShortDate, isPastDue } from "./dateUtils";
import { formatEstimate } from "./estimate";
import { formatLineage } from "./hierarchy";
import { PriorityBadge } from "./PriorityBadge";
import { isTerminal, type Ticket } from "./types";

export interface SubtaskProgress {
  done: number;
  total: number;
}

interface Props {
  ticket: Ticket;
  /** Ancestor titles, root first, for the part of the chain that is loaded. */
  lineage?: readonly string[] | null;
  subtasks?: SubtaskProgress | null;
  now?: Date;
}

export function TicketCard({ ticket, lineage, subtasks, now = new Date() }: Props) {
  const overdue = isPastDue(ticket.due_at, isTerminal(ticket.status), now);
  return (
    <li className="ticket-card">
      <Link to={`/tickets/${ticket.id}`} className="ticket-card-link">
        {lineage && lineage.length > 0 ? (
          <span className="ticket-card-parent" title={lineage.join(" › ")}>
            ↳ {formatLineage(lineage)}
          </span>
        ) : null}
        <h3 className="ticket-card-title">{ticket.title}</h3>
        {ticket.description ? (
          <p className="ticket-card-desc">{getPlainText(ticket.description)}</p>
        ) : null}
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
          {ticket.comment_count > 0 ? (
            <span
              className="ticket-card-comments"
              aria-label={`${ticket.comment_count} comment${ticket.comment_count === 1 ? "" : "s"}`}
            >
              <Icon name="comment" size={12} />
              {ticket.comment_count}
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
