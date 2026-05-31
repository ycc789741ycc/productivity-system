import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { useDueFlashcards, useReviewFlashcard } from "./queries";
import type { ReviewOutcome } from "./types";

export function FlashcardReviewPage() {
  const due = useDueFlashcards();
  const review = useReviewFlashcard();

  const [revealed, setRevealed] = useState(false);
  const [shuffledIds, setShuffledIds] = useState<string[] | null>(null);

  const serverItems = due.data?.items ?? [];
  const currentId = shuffledIds !== null ? shuffledIds[0] : serverItems[0]?.id;
  const current = currentId ? (serverItems.find(c => c.id === currentId) ?? null) : null;
  const remaining = due.data?.total ?? 0;

  // Keep the shuffled ID list in sync with the server list after each review.
  // Uses the functional setter to avoid a stale closure on shuffledIds.
  useEffect(() => {
    setShuffledIds(prev => {
      if (prev === null) return null;
      const serverIds = new Set(serverItems.map(c => c.id));
      const filtered = prev.filter(id => serverIds.has(id));
      const filteredSet = new Set(filtered);
      const newIds = serverItems.filter(c => !filteredSet.has(c.id)).map(c => c.id);
      // Insert newly-due cards at random positions after position 0 so they
      // don't interrupt the card already at the front of the queue.
      const result = [...filtered];
      for (const id of newIds) {
        const pos = result.length > 0 ? 1 + Math.floor(Math.random() * result.length) : 0;
        result.splice(pos, 0, id);
      }
      return result;
    });
  }, [due.data]);

  const onShuffle = () => {
    const ids = serverItems.map(c => c.id);
    for (let i = ids.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [ids[i], ids[j]] = [ids[j], ids[i]];
    }
    setShuffledIds(ids);
  };

  // When the current card changes (due-queue refetches after a review),
  // hide the answer again. Without this, the next card would show up
  // with the previous card's back face already revealed.
  useEffect(() => {
    setRevealed(false);
  }, [current?.id]);

  const onAnswer = (outcome: ReviewOutcome) => {
    if (!current) return;
    // Reset eagerly so the next card never appears with the back face
    // already revealed — including the edge case where the same card id
    // cycles back into the queue after a "forgot" reschedule.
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

  if (!current) {
    return (
      <div className="page">
        <header className="page-header">
          <h1>Review</h1>
        </header>
        <div className="card">
          <p>All caught up — no flashcards are due right now.</p>
          <Link to="/flashcards">
            <button type="button" className="secondary">
              Back to flashcards
            </button>
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <header className="page-header row" style={{ justifyContent: "space-between" }}>
        <h1>Review</h1>
        <div className="row" style={{ gap: "1rem", alignItems: "center" }}>
          <button type="button" className="secondary" onClick={onShuffle}>
            Shuffle
          </button>
          <span className="muted" aria-live="polite">
            {remaining} card{remaining === 1 ? "" : "s"} due
          </span>
        </div>
      </header>

      <article className="card" aria-label="Flashcard">
        <h2 style={{ marginTop: 0 }}>{current.front}</h2>
        <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
          Progress: {current.iteration} / {current.max_iterations}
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
            <button type="button" onClick={() => onAnswer("got_it")} disabled={review.isPending}>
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
    </div>
  );
}
