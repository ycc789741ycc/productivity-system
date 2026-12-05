import { useDeferredValue, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Icon } from "../Icon";
import { READ_STATE_LABEL, formatDate } from "./format";
import { LinkedToFilter, type LinkedTo } from "./LinkedToFilter";
import { useMaterials, useSetMaterialRead } from "./queries";
import type { MaterialSummary, ReadFilter } from "./types";

const FILTERS: { value: ReadFilter | "all"; label: string }[] = [
  { value: "all", label: "All" },
  { value: "unread", label: "Unread" },
  { value: "read", label: "Read" },
];

function MaterialCard({
  material,
  onTag,
}: {
  material: MaterialSummary;
  onTag: (tag: string) => void;
}) {
  const setRead = useSetMaterialRead();
  const isRead = material.read_state === "read";
  const uses = [
    material.ticket_count
      ? `${material.ticket_count} ticket${material.ticket_count === 1 ? "" : "s"}`
      : null,
    material.skill_count
      ? `${material.skill_count} skill${material.skill_count === 1 ? "" : "s"}`
      : null,
  ].filter(Boolean);

  return (
    <li className={`card material-card is-${material.read_state}`}>
      <div className="material-card-head">
        <Link to={`/knowledge/${material.id}`} className="material-card-title">
          {material.title}
        </Link>
        {isRead ? null : (
          <span className={`badge material-state is-${material.read_state}`}>
            {READ_STATE_LABEL[material.read_state]}
          </span>
        )}
      </div>
      {material.excerpt ? <p className="material-card-excerpt muted">{material.excerpt}</p> : null}
      <div className="material-card-meta">
        {material.origin === "ChatGPT" ? (
          <span className="badge badge-tag">From ChatGPT</span>
        ) : null}
        {material.tags.map((tag) => (
          <button
            key={tag}
            type="button"
            className="badge badge-tag tag-filter"
            onClick={() => onTag(tag)}
          >
            #{tag}
          </button>
        ))}
        <span className="muted">
          {[...uses, `updated ${formatDate(material.updated_at)}`].join(" · ")}
        </span>
        <button
          type="button"
          className="ghost material-card-read"
          onClick={() => setRead.mutate({ id: material.id, isRead: !isRead })}
          disabled={setRead.isPending}
        >
          {isRead ? "Mark unread" : "Mark read"}
        </button>
      </div>
    </li>
  );
}

export function KnowledgePage() {
  const [read, setRead] = useState<ReadFilter | "all">("all");
  const [tag, setTag] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const q = useDeferredValue(query.trim());
  // In the URL, so a ticket or skill can link to its slice of the library.
  const [params, setParams] = useSearchParams();
  const linkedTo: LinkedTo = {
    projectId: params.get("project"),
    goalId: params.get("goal"),
    skillId: params.get("goal") ? params.get("skill") : null,
  };
  const onLinkedTo = (next: LinkedTo) => {
    const entries = Object.entries({
      project: next.projectId,
      goal: next.goalId,
      skill: next.skillId,
    }).filter((e): e is [string, string] => Boolean(e[1]));
    setParams(new URLSearchParams(entries), { replace: true });
  };
  const materials = useMaterials({
    read: read === "all" ? undefined : read,
    tag: tag ?? undefined,
    q: q || undefined,
    ticket_id: linkedTo.projectId ?? undefined,
    learning_goal_id: linkedTo.skillId ? undefined : (linkedTo.goalId ?? undefined),
    learning_skill_id: linkedTo.skillId ?? undefined,
    limit: 100,
  });
  const isFiltered =
    read !== "all" || tag !== null || q !== "" || Boolean(linkedTo.projectId ?? linkedTo.goalId);

  return (
    <div className="page knowledge-page">
      <header className="page-header">
        <div className="page-title">
          <h1>Materials</h1>
          <span className="page-subtitle">
            Research and reading, saved by you or by ChatGPT, linked to your tickets and skills.
          </span>
        </div>
        <div className="page-header-actions">
          <Link to="/knowledge/new" className="button">
            <Icon name="plus" /> New material
          </Link>
        </div>
      </header>

      <div className="toolbar">
        <div className="segmented" role="group" aria-label="Read state">
          {FILTERS.map((f) => (
            <button
              key={f.value}
              type="button"
              aria-pressed={read === f.value}
              onClick={() => setRead(f.value)}
            >
              {f.label}
            </button>
          ))}
        </div>
        <LinkedToFilter value={linkedTo} onChange={onLinkedTo} />
        {tag ? (
          <button
            type="button"
            className="badge badge-tag tag-filter is-active"
            onClick={() => setTag(null)}
          >
            #{tag} <span aria-label="Clear tag">×</span>
          </button>
        ) : null}
        <input
          type="search"
          className="knowledge-search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search titles and text"
          aria-label="Search materials"
        />
        {materials.data ? (
          <span className="toolbar-hint">
            {materials.data.total} material{materials.data.total === 1 ? "" : "s"}
          </span>
        ) : null}
      </div>

      {materials.isPending ? (
        <p className="loading">Loading materials…</p>
      ) : materials.error ? (
        <p className="error" role="alert">
          {materials.error.detail ?? "Could not load your materials."}
        </p>
      ) : materials.data.items.length === 0 ? (
        <div className="card empty-state">
          <Icon name="book" size={24} />
          {isFiltered ? (
            <h2>Nothing matches</h2>
          ) : (
            <>
              <h2>No materials yet</h2>
              <p className="muted" style={{ margin: 0 }}>
                When you research something with ChatGPT, ask it to “save this as a reading material
                for the ticket”. Or add your own notes and links with New material.
              </p>
            </>
          )}
        </div>
      ) : (
        <ul className="material-list">
          {materials.data.items.map((m) => (
            <MaterialCard key={m.id} material={m} onTag={setTag} />
          ))}
        </ul>
      )}
    </div>
  );
}
