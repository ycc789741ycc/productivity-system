import { useState } from "react";
import { Link } from "react-router-dom";

import type { TicketAncestor } from "./types";

interface Props {
  title: string;
  isArchived: boolean;
  ancestors: readonly TicketAncestor[];
}

/** Board / root / … / parent / this. On a narrow screen the ancestors
 * between the root and the direct parent fold into a "…" button. */
export function TicketBreadcrumb({ title, isArchived, ancestors }: Props) {
  const [isExpanded, setIsExpanded] = useState(false);
  const hasMiddle = ancestors.length > 2;
  return (
    <nav className={isExpanded ? "breadcrumb is-expanded" : "breadcrumb"} aria-label="Breadcrumb">
      <Link to={isArchived ? "/tickets/archive" : "/tickets"}>
        {isArchived ? "Archive" : "Board"}
      </Link>
      <span aria-hidden="true">/</span>
      {ancestors.map((a, i) => {
        const isMiddle = hasMiddle && i > 0 && i < ancestors.length - 1;
        return (
          <span key={a.id} className={isMiddle ? "breadcrumb-crumb is-middle" : "breadcrumb-crumb"}>
            <Link to={`/tickets/${a.id}`}>{a.title}</Link>
            <span aria-hidden="true">/</span>
            {hasMiddle && i === 0 && !isExpanded ? (
              <>
                <button
                  type="button"
                  className="ghost breadcrumb-more"
                  aria-label={`Show ${ancestors.length - 2} more parent tickets`}
                  onClick={() => setIsExpanded(true)}
                >
                  …
                </button>
                <span className="breadcrumb-more-sep" aria-hidden="true">
                  /
                </span>
              </>
            ) : null}
          </span>
        );
      })}
      <span aria-current="page">{title}</span>
    </nav>
  );
}
