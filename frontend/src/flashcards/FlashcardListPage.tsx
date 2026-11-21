import { useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { FlashcardCreateForm } from "./FlashcardCreateForm";
import { FlashcardListItem } from "./FlashcardListItem";
import { useDueFlashcards, useFlashcardList } from "./queries";
import type { ArchiveFilter } from "./types";

const FILTER_OPTIONS: { value: ArchiveFilter; label: string }[] = [
  { value: "active", label: "Active" },
  { value: "archived", label: "Archived" },
  { value: "all", label: "All" },
];

export function FlashcardListPage() {
  const [filter, setFilter] = useState<ArchiveFilter>("active");
  const [showCreate, setShowCreate] = useState(false);

  const list = useFlashcardList({ archived: filter, limit: 100 });
  const due = useDueFlashcards();
  const dueTotal = due.data?.total ?? 0;
  const now = new Date();

  return (
    <div className="page">
      <header className="page-header">
        <div className="page-title">
          <h1>Library</h1>
          <span className="page-subtitle">
            {dueTotal > 0 ? `${dueTotal} due now` : "Nothing due right now"}
          </span>
        </div>
        <div className="page-header-actions">
          <button
            type="button"
            className="secondary"
            onClick={() => setShowCreate((s) => !s)}
            aria-expanded={showCreate}
          >
            {showCreate ? null : <Icon name="plus" />}
            {showCreate ? "Close" : "New flashcard"}
          </button>
          <Link to="/flashcards/review" className="button">
            Start review{dueTotal > 0 ? ` · ${dueTotal}` : ""}
          </Link>
        </div>
      </header>

      {showCreate ? (
        <FlashcardCreateForm
          onCreated={() => setShowCreate(false)}
          onCancel={() => setShowCreate(false)}
        />
      ) : null}

      <div className="toolbar">
        <div className="segmented" role="tablist" aria-label="Filter">
          {FILTER_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              role="tab"
              aria-selected={filter === opt.value}
              onClick={() => setFilter(opt.value)}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {list.isPending ? (
        <p className="loading">Loading flashcards…</p>
      ) : list.error ? (
        <p className="error" role="alert">
          {list.error.detail ?? "Could not load flashcards."}
        </p>
      ) : list.data.items.length === 0 ? (
        <div className="card empty-state">
          <p className="muted" style={{ margin: 0 }}>
            No {filter === "active" ? "active" : filter === "archived" ? "archived" : ""} flashcards
            yet.
          </p>
        </div>
      ) : (
        <div className="library-list">
          <div className="library-head" aria-hidden="true">
            <span>Card</span>
            <span>Tags</span>
            <span>Progress</span>
            <span>Next review</span>
            <span />
          </div>
          {list.data.items.map((card) => (
            <FlashcardListItem key={card.id} card={card} now={now} />
          ))}
        </div>
      )}
    </div>
  );
}
