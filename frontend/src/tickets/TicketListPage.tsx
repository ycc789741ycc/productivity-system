import { useState } from "react";
import { Link } from "react-router-dom";

import { GanttView } from "./GanttView";
import { KanbanBoard } from "./KanbanBoard";
import { StatusBadge } from "./StatusBadge";
import { TicketCreateForm } from "./TicketCreateForm";
import { useTicketList } from "./queries";
import { TICKET_PRIORITIES, type TicketListFilters, type TicketPriority } from "./types";

type ViewMode = "board" | "gantt" | "archive";

function ArchiveView({ filters }: { filters: TicketListFilters }) {
  const list = useTicketList({ ...filters, archived: "archived", limit: 100 });
  if (list.isPending) return <p className="loading">Loading archive…</p>;
  if (list.error) {
    return (
      <p className="error" role="alert">
        {list.error.detail ?? "Could not load archive."}
      </p>
    );
  }
  const items = list.data.items;
  if (items.length === 0) {
    return (
      <div className="card muted">
        Nothing archived yet. Tickets move here automatically once they've been Done for a week.
      </div>
    );
  }
  return (
    <ul className="ticket-list">
      {items.map((t) => (
        <li className="ticket-card" key={t.id}>
          <Link to={`/tickets/${t.id}`} className="ticket-card-link">
            <div className="ticket-card-header">
              <h3>{t.title}</h3>
              <div className="ticket-card-badges">
                <StatusBadge status={t.status} />
              </div>
            </div>
            <p className="ticket-card-meta muted">
              Resolved: {t.resolved_at ? new Date(t.resolved_at).toLocaleDateString() : "—"}
            </p>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function TicketListPage() {
  const [view, setView] = useState<ViewMode>("board");
  const [priority, setPriority] = useState<TicketPriority | "">("");
  const [showForm, setShowForm] = useState(false);

  const filters: TicketListFilters = priority ? { priority } : {};

  return (
    <div className="page tickets-board">
      <header className="page-header">
        <h1>Tickets</h1>
        <div className="page-header-actions">
          <div className="view-tabs" role="tablist" aria-label="View mode">
            <button
              type="button"
              role="tab"
              aria-selected={view === "board"}
              className={view === "board" ? "tab-active" : "secondary"}
              onClick={() => setView("board")}
            >
              Board
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === "gantt"}
              className={view === "gantt" ? "tab-active" : "secondary"}
              onClick={() => setView("gantt")}
            >
              Gantt
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === "archive"}
              className={view === "archive" ? "tab-active" : "secondary"}
              onClick={() => setView("archive")}
            >
              Archive
            </button>
          </div>
          {view !== "archive" ? (
            <label className="inline-filter">
              <span>Priority</span>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as TicketPriority | "")}
              >
                <option value="">All</option>
                {TICKET_PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {view !== "archive" ? (
            <button type="button" onClick={() => setShowForm((v) => !v)}>
              {showForm ? "Close" : "New ticket"}
            </button>
          ) : null}
        </div>
      </header>

      {showForm && view !== "archive" ? (
        <TicketCreateForm onCreated={() => setShowForm(false)} />
      ) : null}

      {view === "board" ? (
        <KanbanBoard query={filters} />
      ) : view === "gantt" ? (
        <GanttView filters={filters} />
      ) : (
        <ArchiveView filters={filters} />
      )}
    </div>
  );
}
