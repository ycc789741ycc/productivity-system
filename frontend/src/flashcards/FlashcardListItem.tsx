import { useState } from "react";

import {
  useArchiveFlashcard,
  useDeleteFlashcard,
  useFlashcardTags,
  useUpdateFlashcard,
} from "./queries";
import { getPlainText, MarkdownField } from "../markdown";
import { RowMenu } from "../RowMenu";
import { getOverdueLabel } from "./overdue";
import { TagInput } from "./TagInput";
import type { Flashcard } from "./types";
import { FLASHCARD_MAX_ITERATIONS, FLASHCARD_MIN_ITERATIONS } from "./types";

interface Props {
  card: Flashcard;
  now?: Date;
}

function formatNextReview(iso: string | null, now: Date): { label: string; isDue: boolean } {
  if (!iso) return { label: "—", isDue: false };
  const overdue = getOverdueLabel(iso, now);
  if (overdue !== null) return { label: overdue, isDue: true };
  return {
    label: new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }),
    isDue: false,
  };
}

export function FlashcardListItem({ card, now = new Date() }: Props) {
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
  const frontText = getPlainText(card.front);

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
    if (!window.confirm(`Delete flashcard "${frontText}"? This cannot be undone.`)) return;
    del.mutate(card.id);
  };

  if (editing) {
    return (
      <div className="library-edit">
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
          <MarkdownField
            label="Back"
            value={back}
            onChange={setBack}
            maxLength={10000}
            rows={3}
            required
          />
          <label>
            <span>Tags</span>
            <TagInput value={tags} onChange={setTags} suggestions={existingTags.data?.tags ?? []} />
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
      </div>
    );
  }

  const next = formatNextReview(card.next_review_at, now);
  const pct = Math.min(100, Math.round((card.iteration / card.max_iterations) * 100));

  return (
    <article className="library-row" aria-label={frontText}>
      <h3 className="library-front" style={{ margin: 0, fontSize: 14 }}>
        {frontText}
      </h3>
      {/* The answer is intentionally not rendered here — peeking at it
          outside a review undermines spaced repetition. It's still
          editable via the Edit action, and revealed by the review page. */}
      <div className="library-tags">
        {card.tags.map((tag) => (
          <span key={tag} className="badge badge-tag">
            {tag}
          </span>
        ))}
      </div>
      {isArchived ? (
        <div className="library-progress">
          <span className="badge badge-done" aria-label="Archived">
            Archived
          </span>
        </div>
      ) : (
        <div className="library-progress" aria-label="Active">
          <div className="progress" aria-hidden="true">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>
          <span>
            {card.iteration} / {card.max_iterations}
          </span>
        </div>
      )}
      <span
        className={next.isDue ? "library-next is-due" : "library-next"}
        title={
          card.last_reviewed_at
            ? `Last reviewed ${new Date(card.last_reviewed_at).toLocaleString()}`
            : "Not reviewed yet"
        }
      >
        {isArchived ? "—" : next.label}
      </span>
      <div className="library-actions">
        <RowMenu
          label={`Actions for ${frontText}`}
          items={[
            { label: "Edit", onSelect: startEditing },
            {
              label: isArchived ? "Reopen" : "Archive",
              onSelect: () => archive.mutate({ id: card.id, archived: !isArchived }),
              disabled: archive.isPending,
            },
            { label: "Delete", onSelect: onDelete, disabled: del.isPending, isDanger: true },
          ]}
        />
      </div>
    </article>
  );
}
