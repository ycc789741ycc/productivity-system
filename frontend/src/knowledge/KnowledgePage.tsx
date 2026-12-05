import { useDeferredValue, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Icon } from "../Icon";
import { READ_STATE_LABEL, formatDate } from "./format";
import { LinkedToFilter, type LinkedTo } from "./LinkedToFilter";
import { useDeleteMaterials, useMaterials, useSetMaterialRead } from "./queries";
import type { MaterialSummary, ReadFilter } from "./types";

const FILTERS: { value: ReadFilter | "all"; label: string }[] = [
  { value: "all", label: "All" },
  { value: "unread", label: "Unread" },
  { value: "read", label: "Read" },
];

function MaterialCard({
  material,
  onTag,
  selection,
}: {
  material: MaterialSummary;
  onTag: (tag: string) => void;
  /** Present while selecting materials to delete. */
  selection?: { isSelected: boolean; onToggle: () => void };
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
    <li
      className={`card material-card is-${material.read_state}${selection?.isSelected ? " is-selected" : ""}`}
    >
      <div className="material-card-head">
        {selection ? (
          <input
            type="checkbox"
            checked={selection.isSelected}
            onChange={selection.onToggle}
            aria-label={`Select ${material.title}`}
          />
        ) : null}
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
        {selection ? null : (
          <button
            type="button"
            className="ghost material-card-read"
            onClick={() => setRead.mutate({ id: material.id, isRead: !isRead })}
            disabled={setRead.isPending}
          >
            {isRead ? "Mark unread" : "Mark read"}
          </button>
        )}
      </div>
    </li>
  );
}

function SelectionBar({
  shownIds,
  selected,
  onSelected,
  onDone,
}: {
  shownIds: string[];
  selected: Set<string>;
  onSelected: (next: Set<string>) => void;
  onDone: () => void;
}) {
  const remove = useDeleteMaterials();
  const [isConfirming, setConfirming] = useState(false);
  // Only what's on screen: a material a filter hides is never deleted unseen.
  const ids = shownIds.filter((id) => selected.has(id));
  const count = ids.length;
  const label = `${count} material${count === 1 ? "" : "s"}`;
  const isAll = count > 0 && count === shownIds.length;

  return (
    <div className="card material-selection" role="region" aria-label="Selected materials">
      {isConfirming ? (
        <>
          <span>
            Delete {label}? Their links to tickets and skills go too; tests that cite them keep
            their quoted excerpts.
          </span>
          <div className="row">
            <button
              type="button"
              className="danger-solid"
              disabled={remove.isPending}
              onClick={() =>
                remove.mutate(ids, {
                  onSuccess: () => {
                    setConfirming(false);
                    onDone();
                  },
                })
              }
            >
              {remove.isPending ? "Deleting…" : `Delete ${label}`}
            </button>
            <button type="button" className="secondary" onClick={() => setConfirming(false)}>
              Cancel
            </button>
          </div>
        </>
      ) : (
        <>
          <span>{count ? `${label} selected` : "Select materials to delete"}</span>
          <div className="row">
            <button
              type="button"
              className="secondary"
              onClick={() => onSelected(new Set(isAll ? [] : shownIds))}
            >
              {isAll ? "Clear selection" : `Select all ${shownIds.length} shown`}
            </button>
            <button
              type="button"
              className="danger"
              disabled={count === 0}
              onClick={() => setConfirming(true)}
            >
              Delete…
            </button>
            <button type="button" className="ghost" onClick={onDone}>
              Done
            </button>
          </div>
        </>
      )}
      {remove.error ? (
        <p role="alert" className="error">
          {remove.error.detail ?? "Could not delete the materials."}
        </p>
      ) : null}
    </div>
  );
}

export function KnowledgePage() {
  const [read, setRead] = useState<ReadFilter | "all">("all");
  const [tag, setTag] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  // null while not selecting.
  const [selected, setSelected] = useState<Set<string> | null>(null);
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
          {selected ? null : (
            <button type="button" className="secondary" onClick={() => setSelected(new Set())}>
              Select
            </button>
          )}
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

      {selected && materials.data?.items.length ? (
        <SelectionBar
          shownIds={materials.data.items.map((m) => m.id)}
          selected={selected}
          onSelected={setSelected}
          onDone={() => setSelected(null)}
        />
      ) : null}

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
            <MaterialCard
              key={m.id}
              material={m}
              onTag={setTag}
              selection={
                selected
                  ? {
                      isSelected: selected.has(m.id),
                      onToggle: () => {
                        const next = new Set(selected);
                        if (!next.delete(m.id)) next.add(m.id);
                        setSelected(next);
                      },
                    }
                  : undefined
              }
            />
          ))}
        </ul>
      )}
    </div>
  );
}
