import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { getOverdueLabel } from "./overdue";
import { useDueFlashcards, useFlashcardTags, useReviewFlashcard } from "./queries";
import type { ReviewOutcome } from "./types";

export function FlashcardReviewPage() {
  const due = useDueFlashcards();
  const review = useReviewFlashcard();
  const tagList = useFlashcardTags();

  const [revealed, setRevealed] = useState(false);
  const [shuffledIds, setShuffledIds] = useState<string[] | null>(null);
  const [tagFilter, setTagFilter] = useState<string | null>(null);

  const allItems = due.data?.items ?? [];

  // Cards visible under the current tag filter.
  const visibleItems = useMemo(
    () => (tagFilter === null ? allItems : allItems.filter((c) => c.tags.includes(tagFilter))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [allItems, tagFilter],
  );

  // Reset shuffle when the filter changes.
  useEffect(() => {
    setShuffledIds(null);
  }, [tagFilter]);

  // Keep the shuffled ID list in sync with the visible list after each review.
  useEffect(() => {
    setShuffledIds((prev) => {
      if (prev === null) return null;
      const visibleIds = new Set(visibleItems.map((c) => c.id));
      const filtered = prev.filter((id) => visibleIds.has(id));
      const filteredSet = new Set(filtered);
      const newIds = visibleItems.filter((c) => !filteredSet.has(c.id)).map((c) => c.id);
      const result = [...filtered];
      for (const id of newIds) {
        const pos = result.length > 0 ? 1 + Math.floor(Math.random() * result.length) : 0;
        result.splice(pos, 0, id);
      }
      return result;
    });
  }, [visibleItems]);

  const currentId = shuffledIds !== null ? shuffledIds[0] : visibleItems[0]?.id;
  const current = currentId ? (visibleItems.find((c) => c.id === currentId) ?? null) : null;
  const remaining = visibleItems.length;
  const overdueLabel = current ? getOverdueLabel(current.next_review_at, new Date()) : null;

  useEffect(() => {
    setRevealed(false);
  }, [current?.id]);

  const onShuffle = () => {
    const ids = visibleItems.map((c) => c.id);
    for (let i = ids.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [ids[i], ids[j]] = [ids[j]!, ids[i]!];
    }
    setShuffledIds(ids);
  };

  const onAnswer = (outcome: ReviewOutcome) => {
    if (!current) return;
    setRevealed(false);
    review.mutate({ id: current.id, outcome });
  };

  if (due.isPending) {
    return <div className="loading">Loading review queue…</div>;
  }
  if (due.error) {
    return (
      <p className="error" role="alert">
        {due.error.detail ?? "Could not load due cards."}
      </p>
    );
  }

  // Collect tags that appear on at least one due card, ordered by the
  // server's tag list (alphabetical) so the buttons don't jump around.
  const dueTags = (tagList.data?.tags ?? []).filter((t) =>
    allItems.some((c) => c.tags.includes(t)),
  );

  return (
    <div className="page">
      <header className="page-header row" style={{ justifyContent: "space-between" }}>
        <h1>Review</h1>
        <div className="row" style={{ gap: "1rem", alignItems: "center" }}>
          <button
            type="button"
            className="secondary"
            onClick={onShuffle}
            disabled={remaining === 0}
          >
            Shuffle
          </button>
          <span className="muted" aria-live="polite">
            {remaining} card{remaining === 1 ? "" : "s"} due
          </span>
        </div>
      </header>

      {dueTags.length > 0 && (
        <div className="row" role="tablist" aria-label="Filter by topic">
          <button
            type="button"
            role="tab"
            aria-selected={tagFilter === null}
            className={tagFilter !== null ? "secondary" : ""}
            onClick={() => setTagFilter(null)}
          >
            All
          </button>
          {dueTags.map((tag) => (
            <button
              key={tag}
              type="button"
              role="tab"
              aria-selected={tagFilter === tag}
              className={tagFilter === tag ? "" : "secondary"}
              onClick={() => setTagFilter(tag)}
            >
              {tag}
            </button>
          ))}
        </div>
      )}

      {!current ? (
        <div className="card">
          {tagFilter !== null ? (
            <p>
              No <strong>{tagFilter}</strong> cards are due right now.{" "}
              <button type="button" className="secondary" onClick={() => setTagFilter(null)}>
                Show all topics
              </button>
            </p>
          ) : (
            <p>All caught up — no flashcards are due right now.</p>
          )}
          <Link to="/flashcards">
            <button type="button" className="secondary">
              Back to flashcards
            </button>
          </Link>
        </div>
      ) : (
        <>
          <article className="card" aria-label="Flashcard">
            <h2 style={{ marginTop: 0 }}>{current.front}</h2>
            <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
              Progress: {current.iteration} / {current.max_iterations}
              {overdueLabel !== null && (
                <span style={{ marginLeft: "0.75rem" }} title={current.next_review_at ?? undefined}>
                  {overdueLabel}
                </span>
              )}
              {current.tags.length > 0 && (
                <span style={{ marginLeft: "0.75rem" }}>
                  {current.tags.map((t) => (
                    <span key={t} className="badge badge-open" style={{ marginRight: "0.25rem" }}>
                      {t}
                    </span>
                  ))}
                </span>
              )}
            </p>
            {revealed ? (
              <p style={{ whiteSpace: "pre-wrap", marginTop: "1rem" }}>{current.back}</p>
            ) : (
              <button type="button" onClick={() => setRevealed(true)} style={{ marginTop: "1rem" }}>
                Show answer
              </button>
            )}

            {revealed ? (
              <div className="row" style={{ marginTop: "1rem" }}>
                <button
                  type="button"
                  className="danger"
                  onClick={() => onAnswer("forgot")}
                  disabled={review.isPending}
                >
                  Forgot
                </button>
                <button
                  type="button"
                  onClick={() => onAnswer("got_it")}
                  disabled={review.isPending}
                >
                  Got it
                </button>
              </div>
            ) : null}

            {review.error ? (
              <p className="error" role="alert">
                {review.error.detail ?? "Could not record review."}
              </p>
            ) : null}
          </article>

          <p>
            <Link to="/flashcards">Back to all flashcards</Link>
          </p>
        </>
      )}
    </div>
  );
}
