import { Link } from "react-router-dom";

import type { Ticket, TicketAncestor, TicketStatus } from "./types";

interface Props {
  ticket: Ticket;
  /** Root first, the direct parent last. */
  ancestors: readonly TicketAncestor[];
  children: readonly Ticket[];
}

interface Row {
  id: string;
  title: string;
  status: TicketStatus;
  depth: number;
  isCurrent: boolean;
}

/** The ticket's place in its tree: every ancestor, itself, and its direct
 * children, indented by depth. Renders nothing for a lone root ticket. */
export function TicketLineage({ ticket, ancestors, children }: Props) {
  if (ancestors.length === 0 && children.length === 0) return null;

  const depth = ancestors.length;
  const rows: Row[] = [
    ...ancestors.map((a, i) => ({ ...a, depth: i, isCurrent: false })),
    { id: ticket.id, title: ticket.title, status: ticket.status, depth, isCurrent: true },
    ...children.map((c) => ({
      id: c.id,
      title: c.title,
      status: c.status,
      depth: depth + 1,
      isCurrent: false,
    })),
  ];

  return (
    <section className="lineage" aria-labelledby="lineage-heading">
      <h2 id="lineage-heading" className="section-label">
        Lineage
      </h2>
      <ol className="lineage-tree">
        {rows.map((row) => (
          <li
            key={row.id}
            className={row.isCurrent ? "lineage-row is-current" : "lineage-row"}
            style={{ paddingLeft: `${row.depth * 20 + 10}px` }}
            aria-current={row.isCurrent ? "page" : undefined}
          >
            {row.depth > 0 ? (
              <span className="lineage-elbow" aria-hidden="true">
                └
              </span>
            ) : null}
            <span
              className={`status-dot status-dot-${row.status.toLowerCase()}`}
              aria-hidden="true"
            />
            {row.isCurrent ? (
              <span className="lineage-title">
                {row.title} <span className="muted">(this ticket)</span>
              </span>
            ) : (
              <Link className="lineage-title" to={`/tickets/${row.id}`}>
                {row.title}
              </Link>
            )}
            <span className="lineage-status">{row.status}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
