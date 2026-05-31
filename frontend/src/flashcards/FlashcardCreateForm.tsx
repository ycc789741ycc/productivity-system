import { useState } from "react";

import { useCreateFlashcard, useFlashcardTags, useGenerateFlashcardAnswer } from "./queries";
import { TagInput } from "./TagInput";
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
  const generate = useGenerateFlashcardAnswer();
  const existingTags = useFlashcardTags();

  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  const [tags, setTags] = useState<string[]>([]);
  // Each card owns its iteration cap. Pre-fill with the system default
  // so the user can submit without thinking about it.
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
        tags,
      },
      {
        onSuccess: (card) => {
          setFront("");
          setBack("");
          setTags([]);
          setMaxIterations(String(FLASHCARD_DEFAULT_ITERATIONS));
          generate.reset();
          onCreated?.(card.id);
        },
      },
    );
  };

  const onGenerate = () => {
    if (!front.trim()) return;
    generate.mutate(front.trim(), {
      onSuccess: ({ back: generated }) => setBack(generated),
    });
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
      <div className="row">
        <button
          type="button"
          className="secondary"
          onClick={onGenerate}
          disabled={!front.trim() || generate.isPending}
          aria-label="Generate answer with AI"
          title={
            !front.trim()
              ? "Type the front first, then I'll generate the answer."
              : "Fill the back using the AI provider configured in Settings."
          }
        >
          {generate.isPending ? "Generating…" : "Generate with AI"}
        </button>
        <span className="muted" style={{ fontSize: "0.85rem", alignSelf: "center" }}>
          Or type the answer yourself.
        </span>
      </div>
      {generate.error ? (
        <p role="alert" className="error">
          {generate.error.detail ?? "Could not generate answer."}
        </p>
      ) : null}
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
