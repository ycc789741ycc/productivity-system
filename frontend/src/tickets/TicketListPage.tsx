import { useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { formatShortDate } from "./dateUtils";
import { GanttView } from "./GanttView";
import { KanbanBoard } from "./KanbanBoard";
import { PriorityBadge } from "./PriorityBadge";
import { StatusBadge } from "./StatusBadge";
import { TicketCreateForm } from "./TicketCreateForm";
import { useTicketList } from "./queries";
import { TICKET_PRIORITIES, type TicketListFilters, type TicketPriority } from "./types";

export type TicketView = "board" | "timeline" | "archive";

const VIEW_COPY: Record<TicketView, { title: string; subtitle: string }> = {
  board: { title: "Board", subtitle: "Drag a card to change its status." },
  timeline: { title: "Timeline", subtitle: "Subtasks sit under their parent." },
  archive: {
    title: "Archive",
    subtitle: "Tickets move here once they've been Done for a week.",
  },
};

function ArchiveView() {
  const list = useTicketList({ archived: "archived", limit: 100 });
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
      <div className="card empty-state">
        <p className="muted">Nothing archived yet.</p>
      </div>
    );
  }
  return (
    <ul className="ticket-list">
      {items.map((t) => (
        <li className="ticket-card" key={t.id}>
          <Link to={`/tickets/${t.id}`} className="ticket-card-link">
            <h3 className="ticket-card-title">{t.title}</h3>
            <div className="ticket-card-meta">
              <StatusBadge status={t.status} />
              <PriorityBadge priority={t.priority} />
              <span>Resolved {t.resolved_at ? formatShortDate(t.resolved_at) : "—"}</span>
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function PriorityFilter({
  value,
  onChange,
}: {
  value: TicketPriority | "";
  onChange: (value: TicketPriority | "") => void;
}) {
  const options: (TicketPriority | "")[] = ["", ...TICKET_PRIORITIES];
  return (
    <div className="pill-group" role="group" aria-label="Filter by priority">
      <span className="pill-group-label">Priority</span>
      {options.map((p) => (
        <button
          key={p || "all"}
          type="button"
          className="pill"
          aria-pressed={value === p}
          onClick={() => onChange(p)}
        >
          {p || "All"}
        </button>
      ))}
    </div>
  );
}

export function TicketListPage({ view }: { view: TicketView }) {
  const [priority, setPriority] = useState<TicketPriority | "">("");
  const [showForm, setShowForm] = useState(false);

  const filters: TicketListFilters = priority ? { priority } : {};
  const copy = VIEW_COPY[view];
  const canCreate = view !== "archive";

  return (
    <div className="page">
      <header className="page-header">
        <div className="page-title">
          <h1>{copy.title}</h1>
          <span className="page-subtitle">{copy.subtitle}</span>
        </div>
        {canCreate ? (
          <div className="page-header-actions">
            <button
              type="button"
              className={showForm ? "secondary" : ""}
              onClick={() => setShowForm((v) => !v)}
              aria-expanded={showForm}
            >
              {showForm ? null : <Icon name="plus" />}
              {showForm ? "Close" : "New ticket"}
            </button>
          </div>
        ) : null}
      </header>

      {showForm && canCreate ? <TicketCreateForm onCreated={() => setShowForm(false)} /> : null}

      {canCreate ? <PriorityFilter value={priority} onChange={setPriority} /> : null}

      {view === "board" ? (
        <KanbanBoard query={filters} />
      ) : view === "timeline" ? (
        <GanttView filters={filters} />
      ) : (
        <ArchiveView />
      )}
    </div>
  );
}
