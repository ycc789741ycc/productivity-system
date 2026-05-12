import { useState } from "react";

import { useCreateFlashcard } from "./queries";
import {
  FLASHCARD_DEFAULT_ITERATIONS,
  FLASHCARD_MAX_ITERATIONS,
  FLASHCARD_MIN_ITERATIONS,
} from "./types";

interface Props {
  onCreated?: (id: string) => void;
  onCancel?: () => void;
}

export function FlashcardCreateForm({ onCreated, onCancel }: Props) {
  const create = useCreateFlashcard();

  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  // Each card owns its iteration cap. Pre-fill with the system default
  // so the user can submit without thinking about it, but every card
  // gets to set its own value here.
  const [maxIterations, setMaxIterations] = useState<string>(String(FLASHCARD_DEFAULT_ITERATIONS));

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!front.trim() || !back.trim()) return;
    const parsed = Number(maxIterations);
    const explicit = Number.isInteger(parsed) ? parsed : FLASHCARD_DEFAULT_ITERATIONS;
    create.mutate(
      {
        front: front.trim(),
        back: back.trim(),
        max_iterations: explicit,
      },
      {
        onSuccess: (card) => {
          setFront("");
          setBack("");
          setMaxIterations(String(FLASHCARD_DEFAULT_ITERATIONS));
          onCreated?.(card.id);
        },
      },
    );
  };

  return (
    <form className="card" onSubmit={onSubmit} aria-label="New flashcard">
      <h2>New flashcard</h2>
      <label>
        <span>Front (prompt)</span>
        <input
          type="text"
          value={front}
          onChange={(e) => setFront(e.target.value)}
          maxLength={500}
          required
        />
      </label>
      <label>
        <span>Back (answer)</span>
        <textarea
          value={back}
          onChange={(e) => setBack(e.target.value)}
          maxLength={10000}
          rows={4}
          required
        />
      </label>
      <label>
        <span>Iterations until archived</span>
        <input
          type="number"
          min={FLASHCARD_MIN_ITERATIONS}
          max={FLASHCARD_MAX_ITERATIONS}
          value={maxIterations}
          onChange={(e) => setMaxIterations(e.target.value)}
          required
        />
      </label>
      {create.error ? (
        <p role="alert" className="error">
          {create.error.detail ?? "Could not create flashcard."}
        </p>
      ) : null}
      <div className="row">
        <button type="submit" disabled={create.isPending || !front.trim() || !back.trim()}>
          {create.isPending ? "Creating…" : "Create"}
        </button>
        {onCancel ? (
          <button
            type="button"
            className="secondary"
            onClick={onCancel}
            disabled={create.isPending}
          >
            Cancel
          </button>
        ) : null}
      </div>
    </form>
  );
}
