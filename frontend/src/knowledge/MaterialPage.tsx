import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { Markdown } from "../markdown";
import { READ_STATE_LABEL, formatDate, getHost } from "./format";
import { MaterialForm } from "./MaterialForm";
import {
  useDeleteMaterial,
  useMaterial,
  useSetMaterialRead,
  useSetTicketLink,
  useUpdateMaterial,
} from "./queries";
import type { LinkedTicket, Material } from "./types";

function TicketRow({ materialId, ticket }: { materialId: string; ticket: LinkedTicket }) {
  const unlink = useSetTicketLink(ticket.id);
  return (
    <li>
      <span className={`status-dot status-dot-${ticket.status.toLowerCase()}`} aria-hidden="true" />
      <Link to={`/tickets/${ticket.id}`}>{ticket.title}</Link>
      <button
        type="button"
        className="ghost link-remove"
        aria-label={`Unlink ${ticket.title}`}
        title="Unlink"
        onClick={() => unlink.mutate({ materialId, isLinked: false })}
        disabled={unlink.isPending}
      >
        ×
      </button>
    </li>
  );
}

function MaterialSide({ material }: { material: Material }) {
  return (
    <aside className="material-side" aria-label="About this material">
      {material.sections.length > 0 ? (
        <section className="card material-side-section">
          <h2 className="section-label">Contents</h2>
          <ol className="material-contents">
            {material.sections.map((s) => (
              <li key={s.slug}>
                <a href={`#${s.slug}`}>{s.title}</a>
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      <section className="card material-side-section">
        <h2 className="section-label">Sources</h2>
        {material.sources.length === 0 ? (
          <p className="muted">No sources.</p>
        ) : (
          <ul className="material-sources">
            {material.sources.map((s) => (
              <li key={s.url}>
                <a href={s.url} target="_blank" rel="noopener noreferrer">
                  {s.title ?? getHost(s.url)}
                </a>
                {s.title ? <span className="muted"> · {getHost(s.url)}</span> : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card material-side-section">
        <h2 className="section-label">Tickets</h2>
        {material.tickets.length === 0 ? (
          <p className="muted">Not linked to a ticket. Link it from a ticket’s Research section.</p>
        ) : (
          <ul className="material-links">
            {material.tickets.map((t) => (
              <TicketRow key={t.id} materialId={material.id} ticket={t} />
            ))}
          </ul>
        )}
      </section>

      {material.skills.length > 0 ? (
        <section className="card material-side-section">
          <h2 className="section-label">Reading for</h2>
          <ul className="material-links">
            {material.skills.map((s) => (
              <li key={s.id}>
                <Link to={`/learn/goals/${s.learning_goal_id}?skill=${s.id}`}>{s.title}</Link>
                <span className="muted"> · {s.goal_title}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {material.citations.length > 0 ? (
        <section className="card material-side-section">
          <h2 className="section-label">Tested by</h2>
          <ul className="material-links">
            {material.citations.map((c) => (
              <li key={`${c.learning_skill_id}-${c.question_number}`}>
                {c.skill_title} · question {c.question_number}
                {c.section_title ? (
                  <>
                    {" "}
                    on <a href={`#${c.section ?? ""}`}>{c.section_title}</a>
                  </>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </aside>
  );
}

export function MaterialPage() {
  const { id } = useParams<{ id: string }>();
  const { hash } = useLocation();
  const navigate = useNavigate();
  const material = useMaterial(id);
  const update = useUpdateMaterial(id ?? "");
  const del = useDeleteMaterial();
  const setRead = useSetMaterialRead();
  // The updated_at the edit started from, while editing: saving over a newer
  // version (ChatGPT can edit materials too) is refused, not silently lost.
  const [editingFrom, setEditingFrom] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const isLoaded = Boolean(material.data);

  // A `material:<id>#<slug>` link lands on its section once the body renders.
  useEffect(() => {
    if (!isLoaded || !hash) return;
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView?.();
  }, [isLoaded, hash]);

  if (material.isPending) return <p className="loading">Loading…</p>;
  if (material.error) {
    return (
      <div className="page">
        <Link to="/knowledge">← Materials</Link>
        <p role="alert" className="error">
          {material.error.status === 404
            ? "Material not found."
            : (material.error.detail ?? "Could not load the material.")}
        </p>
      </div>
    );
  }

  const m = material.data;
  const isRead = m.read_state === "read";

  if (editingFrom) {
    const isStale = update.error?.status === 409;
    return (
      <div className="page material-page">
        <Link to="/knowledge">← Materials</Link>
        <MaterialForm
          material={m}
          heading="Edit material"
          isPending={update.isPending}
          error={
            isStale
              ? new ApiError(
                  409,
                  "This material changed while you were editing (ChatGPT may have updated it). " +
                    "Copy your changes, cancel, and edit the new version.",
                )
              : update.error
          }
          onSubmit={(input) =>
            update.mutate(
              { ...input, expected_updated_at: editingFrom },
              { onSuccess: () => setEditingFrom(null) },
            )
          }
          onCancel={() => {
            update.reset();
            setEditingFrom(null);
          }}
        />
      </div>
    );
  }

  return (
    <div className="page material-page">
      <Link to="/knowledge">← Materials</Link>
      <div className="material-layout">
        <article className="card material-main">
          <header className="material-header">
            <h1>{m.title}</h1>
            <div className="material-header-meta">
              {isRead ? null : (
                <span className={`badge material-state is-${m.read_state}`}>
                  {READ_STATE_LABEL[m.read_state]}
                </span>
              )}
              <span className="muted">
                {m.origin === "ChatGPT" ? "Saved by ChatGPT" : "Added by you"} ·{" "}
                {formatDate(m.created_at)}
                {m.body_updated_at !== m.created_at
                  ? ` · body changed ${formatDate(m.body_updated_at)}`
                  : ""}
              </span>
              {m.created_for ? (
                <span className="material-created-for">
                  Created for{" "}
                  <Link
                    to={
                      m.created_for.kind === "ticket"
                        ? `/tickets/${m.created_for.id}`
                        : `/learn/goals/${m.created_for.id}`
                    }
                  >
                    {m.created_for.title}
                  </Link>
                  : deleted with it unless used elsewhere
                </span>
              ) : null}
              {m.tags.map((tag) => (
                <span key={tag} className="badge badge-tag">
                  #{tag}
                </span>
              ))}
            </div>
            <div className="row material-actions">
              <button
                type="button"
                onClick={() => setRead.mutate({ id: m.id, isRead: !isRead })}
                disabled={setRead.isPending}
              >
                {isRead ? "Mark unread" : "Mark read"}
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => setEditingFrom(m.updated_at)}
              >
                Edit
              </button>
              {confirming ? (
                <>
                  <button
                    type="button"
                    className="danger-solid"
                    onClick={() => del.mutate(m.id, { onSuccess: () => navigate("/knowledge") })}
                    disabled={del.isPending}
                  >
                    {del.isPending ? "Deleting…" : "Confirm delete"}
                  </button>
                  <button type="button" className="secondary" onClick={() => setConfirming(false)}>
                    Cancel
                  </button>
                </>
              ) : (
                <button type="button" className="danger" onClick={() => setConfirming(true)}>
                  Delete
                </button>
              )}
            </div>
            {confirming ? (
              <p className="side-note">
                Deleting removes it from its tickets and skills. Tests that cite it keep their
                snapshot.
              </p>
            ) : null}
            {del.error ? (
              <p role="alert" className="error">
                {del.error.detail ?? "Could not delete."}
              </p>
            ) : null}
          </header>
          {m.body ? (
            <Markdown source={m.body} className="material-body" hasHeadingIds />
          ) : (
            <p className="muted">No text: this material is its sources.</p>
          )}
        </article>
        <MaterialSide material={m} />
      </div>
    </div>
  );
}
