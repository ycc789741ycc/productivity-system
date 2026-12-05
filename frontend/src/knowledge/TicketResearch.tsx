import { useDeferredValue, useState } from "react";
import { Link } from "react-router-dom";

import { Markdown } from "../markdown";
import { READ_STATE_LABEL } from "./format";
import {
  useMaterial,
  useMaterials,
  useSetMaterialRead,
  useSetTicketLink,
  useTicketMaterials,
} from "./queries";
import type { TicketMaterial } from "./types";

/** A material read in place, beside the ticket it informs. */
function ReadingPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const material = useMaterial(id);
  const setRead = useSetMaterialRead();
  const m = material.data;

  return (
    <section className="reading-panel" aria-label="Reading">
      {material.isPending ? (
        <p className="loading">Loading…</p>
      ) : material.error || !m ? (
        <p className="error" role="alert">
          {material.error?.detail ?? "Could not load the material."}
        </p>
      ) : (
        <>
          <header className="reading-panel-head">
            <h3>{m.title}</h3>
            <Link to={`/knowledge/${m.id}`}>Open in library</Link>
            <button
              type="button"
              className="secondary"
              onClick={() => setRead.mutate({ id: m.id, isRead: m.read_state !== "read" })}
              disabled={setRead.isPending}
            >
              {m.read_state === "read" ? "Mark unread" : "Mark read"}
            </button>
            <button type="button" className="ghost" onClick={onClose} aria-label="Close reading">
              ×
            </button>
          </header>
          {m.body ? (
            <Markdown source={m.body} className="reading-panel-body" />
          ) : (
            <p className="muted">No text: open its sources from the library.</p>
          )}
        </>
      )}
    </section>
  );
}

function LinkPicker({
  ticketId,
  linkedIds,
  onDone,
}: {
  ticketId: string;
  linkedIds: Set<string>;
  onDone: () => void;
}) {
  const [query, setQuery] = useState("");
  const q = useDeferredValue(query.trim());
  const results = useMaterials({ q: q || undefined, limit: 8 });
  const link = useSetTicketLink(ticketId);
  const candidates = results.data?.items.filter((m) => !linkedIds.has(m.id)) ?? [];

  return (
    <div className="link-picker">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search your materials"
        aria-label="Search materials to link"
        autoFocus
      />
      {results.isPending ? (
        <p className="muted">Searching…</p>
      ) : candidates.length === 0 ? (
        <p className="muted">
          No materials to link. <Link to="/knowledge/new">Add one</Link>
        </p>
      ) : (
        <ul className="link-picker-results">
          {candidates.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                className="ghost"
                onClick={() =>
                  link.mutate({ materialId: m.id, isLinked: true }, { onSuccess: onDone })
                }
                disabled={link.isPending}
              >
                {m.title}
              </button>
            </li>
          ))}
        </ul>
      )}
      {link.error ? (
        <p role="alert" className="error">
          {link.error.detail ?? "Could not link the material."}
        </p>
      ) : null}
    </div>
  );
}

function ResearchRow({
  ticketId,
  material,
  isOpen,
  onOpen,
}: {
  ticketId: string;
  material: TicketMaterial;
  isOpen: boolean;
  onOpen: () => void;
}) {
  const unlink = useSetTicketLink(ticketId);
  return (
    <li className={`research-row is-${material.read_state}`}>
      <span
        className={`read-dot is-${material.read_state}`}
        aria-label={READ_STATE_LABEL[material.read_state]}
        role="img"
      />
      <button type="button" className="research-title" aria-expanded={isOpen} onClick={onOpen}>
        {material.title}
      </button>
      {material.linked_from === "ancestor" ? (
        <span className="muted research-via">
          from{" "}
          <Link to={`/tickets/${material.ancestor_ticket_id ?? ""}`}>
            {material.ancestor_title}
          </Link>
        </span>
      ) : (
        <button
          type="button"
          className="ghost link-remove"
          aria-label={`Unlink ${material.title}`}
          title="Unlink"
          onClick={() => unlink.mutate({ materialId: material.id, isLinked: false })}
          disabled={unlink.isPending}
        >
          ×
        </button>
      )}
    </li>
  );
}

/** The ticket's reading: its own links and those of its parents (ADR 0012). */
export function TicketResearch({ ticketId }: { ticketId: string }) {
  const materials = useTicketMaterials(ticketId);
  const [isPicking, setPicking] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const items = materials.data?.items ?? [];
  const unread = items.filter((m) => m.read_state !== "read").length;

  return (
    <section className="ticket-detail-section" aria-labelledby="research-heading">
      <div className="ticket-detail-children-head">
        <h2 id="research-heading" className="section-label">
          Research
        </h2>
        {items.length > 0 ? (
          <span className="muted" style={{ fontSize: 12 }}>
            {items.length - unread} of {items.length} read
          </span>
        ) : null}
        <button
          type="button"
          className="secondary"
          onClick={() => setPicking((v) => !v)}
          aria-expanded={isPicking}
        >
          {isPicking ? "Close" : "Link material"}
        </button>
      </div>
      {isPicking ? (
        <LinkPicker
          ticketId={ticketId}
          linkedIds={new Set(items.filter((m) => m.linked_from === "ticket").map((m) => m.id))}
          onDone={() => setPicking(false)}
        />
      ) : null}
      {materials.error ? (
        <p className="error" role="alert">
          {materials.error.detail ?? "Could not load the ticket’s materials."}
        </p>
      ) : items.length > 0 ? (
        <ul className="research-list">
          {items.map((m) => (
            <ResearchRow
              key={m.id}
              ticketId={ticketId}
              material={m}
              isOpen={openId === m.id}
              onOpen={() => setOpenId((v) => (v === m.id ? null : m.id))}
            />
          ))}
        </ul>
      ) : materials.isPending ? null : (
        <p className="muted" style={{ margin: 0, fontSize: 13 }}>
          No research linked. Link a material, or ask ChatGPT to save its findings for this ticket.
        </p>
      )}
      {openId ? <ReadingPanel id={openId} onClose={() => setOpenId(null)} /> : null}
    </section>
  );
}
