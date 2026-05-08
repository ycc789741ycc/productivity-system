import { useState } from "react";

import { GanttView } from "./GanttView";
import { KanbanBoard } from "./KanbanBoard";
import { TicketCreateForm } from "./TicketCreateForm";
import { TICKET_PRIORITIES, type TicketListFilters, type TicketPriority } from "./types";

type ViewMode = "board" | "gantt";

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
          </div>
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
          <button type="button" onClick={() => setShowForm((v) => !v)}>
            {showForm ? "Close" : "New ticket"}
          </button>
        </div>
      </header>

      {showForm ? <TicketCreateForm onCreated={() => setShowForm(false)} /> : null}

      {view === "board" ? <KanbanBoard query={filters} /> : <GanttView filters={filters} />}
    </div>
  );
}
