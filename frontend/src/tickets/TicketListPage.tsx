import { useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
// Direct imports, not "../sprints": its index pulls in pages that import this module.
import { useSprintMembership, useSprintOverview } from "../sprints/queries";
import type { Sprint } from "../sprints/types";
import { useDebouncedValue } from "../useDebouncedValue";
import { useBoardSort } from "./boardSort";
import { countDueWithin, formatShortDate } from "./dateUtils";
import { getTimelineRange } from "./ganttLayout";
import { GanttView } from "./GanttView";
import { KanbanBoard } from "./KanbanBoard";
import { PriorityBadge } from "./PriorityBadge";
import { StatusBadge } from "./StatusBadge";
import { TicketCreateForm } from "./TicketCreateForm";
import { useTicketList } from "./queries";
import {
  TICKET_PRIORITIES,
  type TicketListFilters,
  type TicketListResponse,
  type TicketPriority,
  type TicketSort,
} from "./types";

export type TicketView = "board" | "timeline" | "archive";

const VIEW_COPY: Record<TicketView, { title: string; subtitle: string }> = {
  board: { title: "Board", subtitle: "The current sprint's tickets by status." },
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

const SORTS: { value: TicketSort; label: string; title: string }[] = [
  { value: "newest", label: "Newest", title: "Newest tickets first" },
  {
    value: "due",
    label: "Due date",
    title: "Overdue first, then soonest due; no due date last. Done and Failed stay newest first.",
  },
];

function SortControl({
  value,
  onChange,
}: {
  value: TicketSort;
  onChange: (value: TicketSort) => void;
}) {
  return (
    <div className="pill-group" role="group" aria-label="Sort tickets">
      <span className="pill-group-label">Sort</span>
      {SORTS.map((s) => (
        <button
          key={s.value}
          type="button"
          className="pill"
          aria-pressed={value === s.value}
          title={s.title}
          onClick={() => onChange(s.value)}
        >
          {s.label}
        </button>
      ))}
    </div>
  );
}

type Zoom = "week" | "month" | "quarter";

const ZOOM_PX_PER_DAY: Record<Zoom, number> = { week: 48, month: 26, quarter: 10 };
const ZOOMS: { value: Zoom; label: string }[] = [
  { value: "week", label: "Week" },
  { value: "month", label: "Month" },
  { value: "quarter", label: "Quarter" },
];
const LIST_LIMIT = 100;

function formatRange(start: number, end: number): string {
  const fmt = (ms: number) =>
    new Date(ms).toLocaleDateString(undefined, { month: "short", day: "numeric", timeZone: "UTC" });
  return `${fmt(start)} – ${fmt(end - 86_400_000)}`;
}

function NoActiveSprint() {
  return (
    <div className="card empty-state">
      <p className="muted">
        No sprint is active. The board shows the current sprint&apos;s tickets.
      </p>
      <Link to="/backlog">Plan a sprint from the backlog</Link>
    </div>
  );
}

function getSubtitle(
  view: TicketView,
  data: TicketListResponse | undefined,
  sprint: Sprint | null,
): string {
  if (view === "board" && sprint === null) return VIEW_COPY.board.subtitle;
  if (view === "archive" || !data) return VIEW_COPY[view].subtitle;
  if (view === "timeline") {
    const range = getTimelineRange(data.items);
    return range
      ? `${formatRange(range.start, range.end)} · parents above their subtasks`
      : VIEW_COPY.timeline.subtitle;
  }
  const due = countDueWithin(data.items, 7, new Date());
  return `Sprint ${sprint?.number ?? ""} · ${data.total} ticket${data.total === 1 ? "" : "s"} · ${due} due this week`;
}

export function TicketListPage({ view }: { view: TicketView }) {
  const [priority, setPriority] = useState<TicketPriority | "">("");
  const [search, setSearch] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [zoom, setZoom] = useState<Zoom>("month");
  const [todayRequest, setTodayRequest] = useState(0);
  const [sort, setSort] = useBoardSort();
  const q = useDebouncedValue(search.trim(), 250);
  const overview = useSprintOverview();
  const membership = useSprintMembership();
  const [createError, setCreateError] = useState<string | null>(null);
  const activeSprint = overview.data?.active ?? null;

  const filters: TicketListFilters = {
    ...(priority ? { priority } : {}),
    ...(q ? { q } : {}),
  };
  // The board is the active sprint's; its Done tickets stay on it past the
  // archive cutoff until the sprint closes.
  const boardFilters: TicketListFilters = {
    ...filters,
    ...(sort === "due" ? { sort } : {}),
    sprint_id: activeSprint?.id,
    archived: "all",
  };
  const isBoardReady = view !== "board" || activeSprint !== null;
  const canCreate = view !== "archive";
  // Same key as the board/timeline query, so React Query shares one request.
  const list = useTicketList(
    {
      ...(view === "board" ? boardFilters : filters),
      limit: LIST_LIMIT,
    },
    { isEnabled: isBoardReady },
  );

  const onCreated = (ticketId: string) => {
    setShowForm(false);
    // A ticket made on the board joins the sprint it is looking at.
    if (view !== "board" || !activeSprint) return;
    setCreateError(null);
    membership.mutate(
      { sprintId: activeSprint.id, ticketId, isInSprint: true },
      {
        onError: (err) =>
          setCreateError(
            `Ticket created in the backlog; it could not join the sprint${err.detail ? `: ${err.detail}` : "."}`,
          ),
      },
    );
  };

  const openForm = () => {
    setShowForm(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="page">
      <header className="page-header">
        <div className="page-title">
          <h1>{VIEW_COPY[view].title}</h1>
          <span className="page-subtitle">
            {getSubtitle(view, canCreate && isBoardReady ? list.data : undefined, activeSprint)}
          </span>
        </div>
        {canCreate ? (
          <div className="page-header-actions">
            {view === "board" ? (
              <label className="search-field">
                <Icon name="search" />
                <span className="visually-hidden">Search tickets</span>
                <input
                  type="search"
                  placeholder="Search tickets"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </label>
            ) : (
              <>
                <div className="segmented" role="group" aria-label="Zoom">
                  {ZOOMS.map((z) => (
                    <button
                      key={z.value}
                      type="button"
                      aria-pressed={zoom === z.value}
                      onClick={() => setZoom(z.value)}
                    >
                      {z.label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setTodayRequest((n) => n + 1)}
                >
                  Today
                </button>
              </>
            )}
            <button
              type="button"
              className={showForm ? "secondary" : ""}
              onClick={() => (showForm ? setShowForm(false) : openForm())}
              aria-expanded={showForm}
            >
              {showForm ? null : <Icon name="plus" />}
              {showForm ? "Close" : "New ticket"}
            </button>
          </div>
        ) : null}
      </header>

      {showForm && canCreate ? <TicketCreateForm onCreated={onCreated} /> : null}
      {createError ? (
        <p className="error" role="alert">
          {createError}
        </p>
      ) : null}

      {canCreate ? (
        <div className="toolbar">
          <PriorityFilter value={priority} onChange={setPriority} />
          {view === "board" ? (
            <>
              <SortControl value={sort} onChange={setSort} />
              <span className="toolbar-hint">Drag a card to change its status</span>
            </>
          ) : null}
        </div>
      ) : null}

      {view === "board" ? (
        overview.isPending ? (
          <p className="loading">Loading sprint…</p>
        ) : overview.error ? (
          <p className="error" role="alert">
            {overview.error.detail ?? "Could not load the current sprint."}
          </p>
        ) : activeSprint ? (
          <KanbanBoard query={boardFilters} onAddTicket={openForm} />
        ) : (
          <NoActiveSprint />
        )
      ) : view === "timeline" ? (
        <GanttView filters={filters} pxPerDay={ZOOM_PX_PER_DAY[zoom]} todayRequest={todayRequest} />
      ) : (
        <ArchiveView />
      )}
    </div>
  );
}
