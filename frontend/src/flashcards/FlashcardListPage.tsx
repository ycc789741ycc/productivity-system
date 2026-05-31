import { useState } from "react";
import { Link } from "react-router-dom";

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

  return (
    <div className="page">
      <header className="page-header row" style={{ justifyContent: "space-between" }}>
        <h1>Flashcards</h1>
        <div className="row">
          <Link to="/flashcards/review" className="button-link">
            <button type="button">
              Review{due.data && due.data.total > 0 ? ` (${due.data.total})` : ""}
            </button>
          </Link>
          <Link to="/flashcards/stats" className="button-link">
            <button type="button" className="secondary">
              Stats
            </button>
          </Link>
          <button type="button" onClick={() => setShowCreate((s) => !s)}>
            {showCreate ? "Close" : "New flashcard"}
          </button>
        </div>
      </header>

      {showCreate ? (
        <FlashcardCreateForm
          onCreated={() => setShowCreate(false)}
          onCancel={() => setShowCreate(false)}
        />
      ) : null}

      <div className="row" role="tablist" aria-label="Filter">
        {FILTER_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            role="tab"
            aria-selected={filter === opt.value}
            className={filter === opt.value ? "" : "secondary"}
            onClick={() => setFilter(opt.value)}
          >
            {opt.label}
          </button>
        ))}
      </div>

      {list.isPending ? (
        <p className="loading">Loading flashcards…</p>
      ) : list.error ? (
        <p className="error" role="alert">
          {list.error.detail ?? "Could not load flashcards."}
        </p>
      ) : list.data.items.length === 0 ? (
        <p className="muted">
          No {filter === "active" ? "active" : filter === "archived" ? "archived" : ""} flashcards
          yet.
        </p>
      ) : (
        <div className="flashcard-list">
          {list.data.items.map((card) => (
            <FlashcardListItem key={card.id} card={card} />
          ))}
        </div>
      )}
    </div>
  );
}
