import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { PriorityBadge } from "./PriorityBadge";
import { StatusActions } from "./StatusActions";
import { StatusBadge } from "./StatusBadge";
import { TicketCreateForm } from "./TicketCreateForm";
import { TicketEditForm } from "./TicketEditForm";
import { useArchiveTicket, useDeleteTicket, useTicket, useTicketList } from "./queries";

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
        <Link to="/tickets">← All tickets</Link>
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

  const onDelete = () => {
    if (!id) return;
    del.mutate(id, { onSuccess: () => navigate("/tickets") });
  };

  return (
    <div className="page ticket-detail">
      <Link to="/tickets" className="back-link">
        ← All tickets
      </Link>

      {editing ? (
        <TicketEditForm ticket={t} onDone={() => setEditing(false)} />
      ) : (
        <article className="card">
          <header className="ticket-detail-header">
            <h1>{t.title}</h1>
            <div className="ticket-card-badges">
              <StatusBadge status={t.status} />
              <PriorityBadge priority={t.priority} />
            </div>
          </header>
          {t.description ? (
            <p className="ticket-detail-desc">{t.description}</p>
          ) : (
            <p className="ticket-detail-desc muted">No description</p>
          )}
          <dl className="ticket-detail-meta muted">
            <div>
              <dt>Start</dt>
              <dd>{new Date(t.start_at).toLocaleDateString()}</dd>
            </div>
            <div>
              <dt>Due</dt>
              <dd>{t.due_at ? new Date(t.due_at).toLocaleDateString() : "—"}</dd>
            </div>
            <div>
              <dt>Created</dt>
              <dd>{new Date(t.created_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt>Updated</dt>
              <dd>{new Date(t.updated_at).toLocaleString()}</dd>
            </div>
            {t.resolved_at ? (
              <div>
                <dt>Resolved</dt>
                <dd>{new Date(t.resolved_at).toLocaleString()}</dd>
              </div>
            ) : null}
          </dl>

          {parent ? (
            <p className="ticket-detail-parent">
              <span className="muted">Parent:</span>{" "}
              <Link to={`/tickets/${parent.id}`}>{parent.title}</Link>
            </p>
          ) : null}

          <div className="ticket-detail-children">
            <div className="row" style={{ alignItems: "center" }}>
              <strong>Children ({children.length})</strong>
              <button type="button" className="secondary" onClick={() => setAddingChild((v) => !v)}>
                {addingChild ? "Close" : "Add child ticket"}
              </button>
            </div>
            {children.length > 0 ? (
              <ul>
                {children.map((c) => (
                  <li key={c.id}>
                    <Link to={`/tickets/${c.id}`}>{c.title}</Link> <StatusBadge status={c.status} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted" style={{ fontSize: "0.85rem", margin: "0.4rem 0 0" }}>
                No children yet.
              </p>
            )}
          </div>

          {addingChild ? (
            <TicketCreateForm
              defaultParentId={t.id}
              variant="inline"
              onCancel={() => setAddingChild(false)}
              onCreated={() => setAddingChild(false)}
            />
          ) : null}

          <StatusActions ticket={t} />

          <div className="row">
            <button type="button" onClick={() => setEditing(true)}>
              Edit
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => archive.mutate({ id: t.id, archived: !t.archived_at })}
              disabled={archive.isPending}
            >
              {archive.isPending ? "Working…" : t.archived_at ? "Unarchive" : "Archive"}
            </button>
            {confirming ? (
              <>
                <button
                  type="button"
                  className="danger"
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
        </article>
      )}
    </div>
  );
}
