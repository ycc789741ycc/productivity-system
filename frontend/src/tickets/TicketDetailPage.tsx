import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { formatShortDate, isPastDue } from "./dateUtils";
import { PriorityBadge } from "./PriorityBadge";
import { StatusActions } from "./StatusActions";
import { StatusBadge } from "./StatusBadge";
import { TicketCreateForm } from "./TicketCreateForm";
import { TicketEditForm } from "./TicketEditForm";
import { useArchiveTicket, useDeleteTicket, useTicket, useTicketList } from "./queries";
import { isTerminal } from "./types";

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function TicketDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const ticket = useTicket(id);
  // Pull the user's tickets to resolve parent title and find children. The
  // limit covers the kanban's working set; older items just won't show up
  // here. Trade-off accepted for the MVP.
  const all = useTicketList({ limit: 100, archived: "all" });
  const del = useDeleteTicket();
  const archive = useArchiveTicket();
  const [editing, setEditing] = useState(false);
  const [addingChild, setAddingChild] = useState(false);
  const [confirming, setConfirming] = useState(false);

  if (ticket.isPending) return <p className="loading">Loading…</p>;
  if (ticket.error) {
    return (
      <div className="page">
        <Link to="/tickets">← Board</Link>
        <p role="alert" className="error">
          {ticket.error.status === 404
            ? "Ticket not found."
            : (ticket.error.detail ?? "Could not load ticket.")}
        </p>
      </div>
    );
  }

  const t = ticket.data;
  const parent = t.parent_id ? (all.data?.items.find((x) => x.id === t.parent_id) ?? null) : null;
  const children = all.data?.items.filter((x) => x.parent_id === t.id) ?? [];
  const childrenDone = children.filter((c) => isTerminal(c.status)).length;
  const overdue = isPastDue(t.due_at, isTerminal(t.status), new Date());

  const onDelete = () => {
    if (!id) return;
    del.mutate(id, { onSuccess: () => navigate("/tickets") });
  };

  return (
    <div className="page ticket-detail">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to={t.archived_at ? "/tickets/archive" : "/tickets"}>
          {t.archived_at ? "Archive" : "Board"}
        </Link>
        <span aria-hidden="true">/</span>
        {parent ? (
          <>
            <Link to={`/tickets/${parent.id}`}>{parent.title}</Link>
            <span aria-hidden="true">/</span>
          </>
        ) : null}
        <span aria-current="page">{t.title}</span>
      </nav>

      {editing ? (
        <TicketEditForm ticket={t} onDone={() => setEditing(false)} />
      ) : (
        <div className="ticket-detail-layout">
          <article className="card ticket-detail-main">
            <header className="ticket-detail-header">
              <h1>{t.title}</h1>
              <div className="status-actions">
                <StatusBadge status={t.status} variant="pill" />
                <StatusActions ticket={t} />
              </div>
            </header>

            <section className="ticket-detail-section" aria-labelledby="desc-heading">
              <h2 id="desc-heading" className="section-label">
                Description
              </h2>
              {t.description ? (
                <p className="ticket-detail-desc">{t.description}</p>
              ) : (
                <p className="ticket-detail-desc muted">No description</p>
              )}
            </section>

            <section className="ticket-detail-section" aria-labelledby="children-heading">
              <div className="ticket-detail-children-head">
                <h2 id="children-heading" className="section-label">
                  Subtasks
                </h2>
                {children.length > 0 ? (
                  <>
                    <span className="muted" style={{ fontSize: 12 }}>
                      {childrenDone} of {children.length} resolved
                    </span>
                    <div className="progress" aria-hidden="true">
                      <div
                        className="progress-fill is-done"
                        style={{ width: `${(childrenDone / children.length) * 100}%` }}
                      />
                    </div>
                  </>
                ) : null}
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setAddingChild((v) => !v)}
                  aria-expanded={addingChild}
                >
                  {addingChild ? "Close" : "Add subtask"}
                </button>
              </div>
              {addingChild ? (
                <TicketCreateForm
                  defaultParentId={t.id}
                  variant="inline"
                  onCancel={() => setAddingChild(false)}
                  onCreated={() => setAddingChild(false)}
                />
              ) : null}
              {children.length > 0 ? (
                <ul className="child-list">
                  {children.map((c) => (
                    <li key={c.id} className={isTerminal(c.status) ? "is-resolved" : undefined}>
                      <span
                        className={`status-dot status-dot-${c.status.toLowerCase()}`}
                        aria-hidden="true"
                      />
                      <Link to={`/tickets/${c.id}`}>{c.title}</Link>
                      <span className="child-list-status">{c.status}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                  No subtasks yet.
                </p>
              )}
            </section>
          </article>

          <aside className="ticket-detail-side" aria-label="Properties">
            <div className="card">
              <dl className="props">
                <dt>Priority</dt>
                <dd>
                  <PriorityBadge priority={t.priority} />
                </dd>
                <dt>Parent</dt>
                <dd>
                  {parent ? <Link to={`/tickets/${parent.id}`}>{parent.title}</Link> : "None"}
                </dd>
                <dt>Start</dt>
                <dd>{formatShortDate(t.start_at)}</dd>
                <dt>Due</dt>
                <dd className={overdue ? "is-overdue" : undefined}>
                  {t.due_at ? formatShortDate(t.due_at) : "—"}
                  {overdue ? " · overdue" : ""}
                </dd>
                <dt>Created</dt>
                <dd>{formatDateTime(t.created_at)}</dd>
                <dt>Updated</dt>
                <dd>{formatDateTime(t.updated_at)}</dd>
                <dt>Resolved</dt>
                <dd>{t.resolved_at ? formatDateTime(t.resolved_at) : "—"}</dd>
              </dl>
            </div>

            <div className="side-actions">
              <button type="button" className="secondary" onClick={() => setEditing(true)}>
                Edit details
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => archive.mutate({ id: t.id, archived: !t.archived_at })}
                disabled={archive.isPending}
              >
                {archive.isPending ? "Working…" : t.archived_at ? "Unarchive" : "Archive"}
              </button>
            </div>
            <div className="side-actions">
              {confirming ? (
                <>
                  <button
                    type="button"
                    className="danger-solid"
                    onClick={onDelete}
                    disabled={del.isPending}
                  >
                    {del.isPending ? "Deleting…" : "Confirm delete"}
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setConfirming(false)}
                    disabled={del.isPending}
                  >
                    Cancel
                  </button>
                </>
              ) : (
                <button type="button" className="danger" onClick={() => setConfirming(true)}>
                  Delete
                </button>
              )}
            </div>
            <p className="side-note">Deleting keeps the subtasks; they become top-level tickets.</p>
            {del.error ? (
              <p role="alert" className="error">
                {del.error.detail ?? "Could not delete."}
              </p>
            ) : null}
            {archive.error ? (
              <p role="alert" className="error">
                {archive.error.detail ?? "Could not change archive state."}
              </p>
            ) : null}
          </aside>
        </div>
      )}
    </div>
  );
}
