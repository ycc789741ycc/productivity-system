import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { Markdown } from "../markdown";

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
  // Cards answered since this page mounted; drives the session progress bar.
  const [session, setSession] = useState({ gotIt: 0, forgot: 0 });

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
    review.mutate(
      { id: current.id, outcome },
      {
        onSuccess: () =>
          setSession((s) =>
            outcome === "got_it" ? { ...s, gotIt: s.gotIt + 1 } : { ...s, forgot: s.forgot + 1 },
          ),
      },
    );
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

  const reviewed = session.gotIt + session.forgot;
  const sessionTotal = reviewed + remaining;
  const sessionPct = sessionTotal > 0 ? Math.round((reviewed / sessionTotal) * 100) : 0;

  return (
    <div className="page review-page">
      <header className="page-header">
        <div className="page-title">
          <h1>Review</h1>
        </div>
        <span aria-live="polite" style={{ color: "var(--text-2)", fontWeight: 500 }}>
          {reviewed} reviewed · {remaining} left
        </span>
        <button type="button" className="secondary" onClick={onShuffle} disabled={remaining === 0}>
          <Icon name="shuffle" size={15} />
          Shuffle
        </button>
      </header>

      <div
        className="review-session"
        role="progressbar"
        aria-label="Session progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={sessionPct}
      >
        <div className="progress-fill" style={{ width: `${sessionPct}%` }} />
      </div>

      {dueTags.length > 0 && (
        <div className="pill-group" role="tablist" aria-label="Filter by topic">
          <button
            type="button"
            role="tab"
            className="pill"
            aria-selected={tagFilter === null}
            onClick={() => setTagFilter(null)}
          >
            All · {allItems.length}
          </button>
          {dueTags.map((tag) => (
            <button
              key={tag}
              type="button"
              role="tab"
              className="pill"
              aria-selected={tagFilter === tag}
              onClick={() => setTagFilter(tag)}
            >
              {tag} · {allItems.filter((c) => c.tags.includes(tag)).length}
            </button>
          ))}
        </div>
      )}

      {!current ? (
        <section className="card empty-state">
          {tagFilter !== null ? (
            <>
              <h2>
                No <strong>{tagFilter}</strong> cards due
              </h2>
              <button type="button" className="secondary" onClick={() => setTagFilter(null)}>
                Show all topics
              </button>
            </>
          ) : (
            <>
              <h2>All caught up</h2>
              <p className="muted" style={{ margin: 0 }}>
                {reviewed > 0
                  ? `${session.gotIt} got it · ${session.forgot} forgot this session.`
                  : "No flashcards are due right now."}
              </p>
              <div className="row" style={{ justifyContent: "center" }}>
                <Link to="/flashcards/stats" className="button">
                  See stats
                </Link>
                <Link to="/flashcards" className="button secondary">
                  Back to library
                </Link>
              </div>
            </>
          )}
        </section>
      ) : (
        <article className="review-card" aria-label="Flashcard">
          <div className="review-card-meta">
            {current.tags.map((t) => (
              <span key={t} className="badge badge-tag">
                {t}
              </span>
            ))}
            {overdueLabel !== null && (
              <span className="badge badge-warn" title={current.next_review_at ?? undefined}>
                {overdueLabel}
              </span>
            )}
            <span className="review-card-step">
              Step {current.iteration} of {current.max_iterations}
            </span>
          </div>
          <div className="review-card-body">
            <Markdown source={current.front} className="review-card-front" />
            {revealed ? <Markdown source={current.back} className="review-card-back" /> : null}
          </div>
          <div className="review-card-actions">
            {revealed ? (
              <>
                <button
                  type="button"
                  className="large forgot"
                  onClick={() => onAnswer("forgot")}
                  disabled={review.isPending}
                >
                  Forgot · start over
                </button>
                <button
                  type="button"
                  className="large"
                  onClick={() => onAnswer("got_it")}
                  disabled={review.isPending}
                >
                  {current.iteration + 1 >= current.max_iterations
                    ? "Got it · completes card"
                    : "Got it · next step"}
                </button>
              </>
            ) : (
              <button type="button" className="large dark" onClick={() => setRevealed(true)}>
                Show answer
              </button>
            )}
          </div>
          {review.error ? (
            <p className="error" role="alert" style={{ margin: "0 24px 18px" }}>
              {review.error.detail ?? "Could not record review."}
            </p>
          ) : null}
        </article>
      )}
    </div>
  );
}
