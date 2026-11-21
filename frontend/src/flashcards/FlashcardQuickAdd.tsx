import { useState } from "react";

import { useUserSettings } from "../settings";
import { useCreateFlashcard, useGenerateFlashcardAnswer } from "./queries";
import { FLASHCARD_DEFAULT_ITERATIONS } from "./types";

/**
 * One-row card capture: front, back (or let the AI draft it), add. Tags
 * and the step count are set afterwards from the row's Edit action.
 */
export function FlashcardQuickAdd() {
  const create = useCreateFlashcard();
  const generate = useGenerateFlashcardAnswer();
  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  // Draft only appears when AI drafting is switched on in Settings.
  const canDraft = useUserSettings().data?.news_ai_enabled === true;

  const canSubmit = Boolean(front.trim() && back.trim()) && !create.isPending;

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    create.mutate(
      { front: front.trim(), back: back.trim(), max_iterations: FLASHCARD_DEFAULT_ITERATIONS },
      {
        onSuccess: () => {
          setFront("");
          setBack("");
          generate.reset();
        },
      },
    );
  };

  const onDraft = () => {
    if (!front.trim()) return;
    generate.mutate(front.trim(), { onSuccess: ({ back: drafted }) => setBack(drafted) });
  };

  return (
    <form className="card quick-add" onSubmit={onSubmit} aria-label="Quick add flashcard">
      <label className="quick-add-front">
        <span>Front</span>
        <input
          type="text"
          placeholder="Question or prompt"
          value={front}
          onChange={(e) => setFront(e.target.value)}
          maxLength={500}
        />
      </label>
      <label className="quick-add-back">
        <span>Back</span>
        <input
          type="text"
          placeholder={canDraft ? "Answer — or let AI draft it" : "Answer"}
          value={back}
          onChange={(e) => setBack(e.target.value)}
          maxLength={10000}
        />
      </label>
      {canDraft ? (
        <button
          type="button"
          className="secondary"
          onClick={onDraft}
          disabled={!front.trim() || generate.isPending}
          title={
            front.trim()
              ? "Draft the back with the AI provider configured in Settings"
              : "Type the front first"
          }
        >
          {generate.isPending ? "Drafting…" : "Draft"}
        </button>
      ) : null}
      <button type="submit" className="dark" disabled={!canSubmit}>
        {create.isPending ? "Adding…" : "Add card"}
      </button>
      <p className="quick-add-note">
        Tags and steps (default {FLASHCARD_DEFAULT_ITERATIONS}) can be set after adding · Enter to
        add
      </p>
      {generate.error ? (
        <p role="alert" className="error quick-add-note">
          {generate.error.detail ?? "Could not draft an answer."}
        </p>
      ) : null}
      {create.error ? (
        <p role="alert" className="error quick-add-note">
          {create.error.detail ?? "Could not add the card."}
        </p>
      ) : null}
    </form>
  );
}
