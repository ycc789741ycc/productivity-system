import { useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { useDebouncedValue } from "../useDebouncedValue";
import { FlashcardListItem } from "./FlashcardListItem";
import { FlashcardQuickAdd } from "./FlashcardQuickAdd";
import { useDueFlashcards, useFlashcardList, useFlashcardTags } from "./queries";
import type { ArchiveFilter } from "./types";

const FILTER_OPTIONS: { value: ArchiveFilter; label: string }[] = [
  { value: "active", label: "Active" },
  { value: "archived", label: "Archived" },
  { value: "all", label: "All" },
];

const FILTER_NOUN: Record<ArchiveFilter, string> = {
  active: "active card",
  archived: "archived card",
  all: "card",
};

export function FlashcardListPage() {
  const [filter, setFilter] = useState<ArchiveFilter>("active");
  const [tag, setTag] = useState("");
  const [search, setSearch] = useState("");
  const q = useDebouncedValue(search.trim(), 250);

  const list = useFlashcardList({
    archived: filter,
    limit: 100,
    ...(tag ? { tag } : {}),
    ...(q ? { q } : {}),
  });
  const due = useDueFlashcards();
  const tags = useFlashcardTags();
  const dueTotal = due.data?.total ?? 0;
  const isFiltered = Boolean(tag || q);
  const now = new Date();

  const subtitleParts: string[] = [];
  if (list.data) {
    const n = list.data.total;
    subtitleParts.push(
      `${n} ${isFiltered ? "matching " : ""}${FILTER_NOUN[filter]}${n === 1 ? "" : "s"}`,
    );
  }
  subtitleParts.push(dueTotal > 0 ? `${dueTotal} due now` : "nothing due");

  return (
    <div className="page">
      <header className="page-header">
        <div className="page-title">
          <h1>Library</h1>
          <span className="page-subtitle">{subtitleParts.join(" · ")}</span>
        </div>
        <div className="page-header-actions">
          <Link to="/flashcards/review" className="button">
            Start review{dueTotal > 0 ? ` · ${dueTotal}` : ""}
          </Link>
        </div>
      </header>

      <FlashcardQuickAdd filterTag={tag} />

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
        <label className="select-field">
          <span>Tag</span>
          <select value={tag} onChange={(e) => setTag(e.target.value)}>
            <option value="">All tags</option>
            {(tags.data?.tags ?? []).map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label className="search-field toolbar-end">
          <Icon name="search" />
          <span className="visually-hidden">Search cards</span>
          <input
            type="search"
            placeholder="Search cards"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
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
            {isFiltered ? "No cards match these filters." : `No ${FILTER_NOUN[filter]}s yet.`}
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
