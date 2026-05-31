import { useState } from "react";

import { useArchiveFlashcard, useDeleteFlashcard, useFlashcardTags, useUpdateFlashcard } from "./queries";
import { TagInput } from "./TagInput";
import type { Flashcard } from "./types";
import { FLASHCARD_MAX_ITERATIONS, FLASHCARD_MIN_ITERATIONS } from "./types";

interface Props {
  card: Flashcard;
}

function formatTimestamp(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString();
}

export function FlashcardListItem({ card }: Props) {
  const [editing, setEditing] = useState(false);
  const [front, setFront] = useState(card.front);
  const [back, setBack] = useState(card.back);
  const [tags, setTags] = useState<string[]>(card.tags);
  const [maxIter, setMaxIter] = useState<string>(String(card.max_iterations));

  const update = useUpdateFlashcard(card.id);
  const archive = useArchiveFlashcard();
  const del = useDeleteFlashcard();
  const existingTags = useFlashcardTags();

  const isArchived = card.archived_at !== null;

  const startEditing = () => {
    // Seed from the *current* card prop so a background refetch that
    // updated the card while collapsed cannot leak stale values into
    // the form when the user opens it.
    setFront(card.front);
    setBack(card.back);
    setTags(card.tags);
    setMaxIter(String(card.max_iterations));
    setEditing(true);
  };

  const onSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!front.trim() || !back.trim()) return;
    update.mutate(
      {
        front: front.trim(),
        back: back.trim(),
        max_iterations: Number(maxIter),
        tags,
      },
      { onSuccess: () => setEditing(false) },
    );
  };

  const onCancelEdit = () => {
    setFront(card.front);
    setBack(card.back);
    setTags(card.tags);
    setMaxIter(String(card.max_iterations));
    setEditing(false);
  };

  const onDelete = () => {
    if (!window.confirm(`Delete flashcard "${card.front}"? This cannot be undone.`)) return;
    del.mutate(card.id);
  };

  if (editing) {
    return (
      <form className="card" onSubmit={onSave} aria-label={`Edit flashcard ${card.id}`}>
        <label>
          <span>Front</span>
          <input
            type="text"
            value={front}
            onChange={(e) => setFront(e.target.value)}
            maxLength={500}
            required
          />
        </label>
        <label>
          <span>Back</span>
          <textarea
            value={back}
            onChange={(e) => setBack(e.target.value)}
            maxLength={10000}
            rows={3}
            required
          />
        </label>
        <label>
          <span>Tags</span>
          <TagInput
            value={tags}
            onChange={setTags}
            suggestions={existingTags.data?.tags ?? []}
          />
        </label>
        <label>
          <span>Iterations until archived</span>
          <input
            type="number"
            min={FLASHCARD_MIN_ITERATIONS}
            max={FLASHCARD_MAX_ITERATIONS}
            value={maxIter}
            onChange={(e) => setMaxIter(e.target.value)}
            required
          />
        </label>
        {update.error ? (
          <p className="error" role="alert">
            {update.error.detail ?? "Could not save."}
          </p>
        ) : null}
        <div className="row">
          <button type="submit" disabled={update.isPending}>
            {update.isPending ? "Saving…" : "Save"}
          </button>
          <button
            type="button"
            className="secondary"
            onClick={onCancelEdit}
            disabled={update.isPending}
          >
            Cancel
          </button>
        </div>
      </form>
    );
  }

  return (
    <article className="card">
      <header className="row" style={{ justifyContent: "space-between" }}>
        <h3 style={{ margin: 0 }}>{card.front}</h3>
        <span
          className={isArchived ? "badge badge-done" : "badge badge-open"}
          aria-label={isArchived ? "Archived" : "Active"}
        >
          {isArchived ? "Archived" : `${card.iteration} / ${card.max_iterations}`}
        </span>
      </header>
      {card.tags.length > 0 && (
        <div className="tag-chips" style={{ marginTop: "0.4rem" }}>
          {card.tags.map((tag) => (
            <span key={tag} className="badge badge-open">
              {tag}
            </span>
          ))}
        </div>
      )}
      {/* The answer is intentionally not rendered here — peeking at it
          outside a review undermines spaced repetition. It's still
          editable via the Edit action, and revealed by the review page. */}
      <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
        Next review: {formatTimestamp(card.next_review_at)} · Last reviewed:{" "}
        {formatTimestamp(card.last_reviewed_at)}
      </p>
      <div className="row">
        <button type="button" className="secondary" onClick={startEditing}>
          Edit
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => archive.mutate({ id: card.id, archived: !isArchived })}
          disabled={archive.isPending}
        >
          {isArchived ? "Reopen" : "Archive"}
        </button>
        <button type="button" className="danger" onClick={onDelete} disabled={del.isPending}>
          Delete
        </button>
      </div>
    </article>
  );
}
