import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { TicketResearch } from "../knowledge";
import { Markdown } from "../markdown";

import { StatusActions } from "./StatusActions";
import { StatusBadge } from "./StatusBadge";
import { TicketActivity } from "./TicketActivity";
import { TicketBreadcrumb } from "./TicketBreadcrumb";
import { TicketCreateForm } from "./TicketCreateForm";
import { TicketEditForm } from "./TicketEditForm";
import { TicketLineage } from "./TicketLineage";
import { TicketProperties } from "./TicketProperties";
import { useArchiveTicket, useDeleteTicket, useTicket, useTicketList } from "./queries";
import { isTerminal } from "./types";
import { formatHours, getEstimatedHours } from "./estimate";

export function TicketDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const ticket = useTicket(id);
  // Pull the user's tickets to find children and name parents in history.
  // The limit covers the kanban's working set; older items just won't show
  // up here. Trade-off accepted for the MVP. Ancestors come with the ticket.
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
  const children = all.data?.items.filter((x) => x.parent_id === t.id) ?? [];
  const childrenDone = children.filter((c) => isTerminal(c.status)).length;
  const childrenHours = getEstimatedHours(children);
  const childrenDoneHours = getEstimatedHours(children.filter((c) => c.status === "Done"));
  const titles = new Map<string, string>([
    ...(all.data?.items ?? []).map((x) => [x.id, x.title] as const),
    ...t.ancestors.map((a) => [a.id, a.title] as const),
  ]);

  const onDelete = () => {
    if (!id) return;
    del.mutate(id, { onSuccess: () => navigate("/tickets") });
  };

  return (
    <div className="page ticket-detail">
      <TicketBreadcrumb
        title={t.title}
        isArchived={Boolean(t.archived_at)}
        ancestors={t.ancestors}
      />

      {editing ? (
        <TicketEditForm ticket={t} onDone={() => setEditing(false)} />
      ) : (
        <div className="ticket-detail-layout">
          <article className="card ticket-detail-main">
            <TicketLineage ticket={t} ancestors={t.ancestors} children={children} />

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
                <Markdown source={t.description} className="ticket-detail-desc" />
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
                      {childrenHours > 0
                        ? ` · ${formatHours(childrenDoneHours)} of ${formatHours(childrenHours)} done`
                        : null}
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

            <TicketResearch ticketId={t.id} />

            <TicketActivity ticket={t} titles={titles} />
          </article>

          <aside className="ticket-detail-side" aria-label="Properties">
            <TicketProperties ticket={t} parentCandidates={all.data?.items ?? []} />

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
            <p className="side-note">
              Deleting keeps the subtasks; they become top-level tickets. Materials created for this
              ticket are deleted too, unless they are used elsewhere.
            </p>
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
