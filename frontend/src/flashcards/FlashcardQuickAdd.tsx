import { useState } from "react";

import { MarkdownField } from "../markdown";
import { useUserSettings } from "../settings";
import { useCreateFlashcard, useFlashcardTags, useGenerateFlashcardAnswer } from "./queries";
import { TagInput } from "./TagInput";
import { FLASHCARD_DEFAULT_ITERATIONS } from "./types";

interface Props {
  /** The list's active tag filter; a card added while it is set gets that tag. */
  filterTag?: string;
}

/**
 * Card capture: front, back (or let the AI draft it), tags, add. The step
 * count is set afterwards from the row's Edit action. Tags survive an add
 * because cards tend to be captured in batches on one topic.
 */
export function FlashcardQuickAdd({ filterTag = "" }: Props) {
  const create = useCreateFlashcard();
  const generate = useGenerateFlashcardAnswer();
  const existingTags = useFlashcardTags();
  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  const [tags, setTags] = useState<string[]>(filterTag ? [filterTag] : []);
  // Picking a new filter adds it to the tags without touching what was typed.
  const [seenFilterTag, setSeenFilterTag] = useState(filterTag);
  if (filterTag !== seenFilterTag) {
    setSeenFilterTag(filterTag);
    if (filterTag && !tags.includes(filterTag)) setTags([...tags, filterTag]);
  }
  // Draft only appears when AI drafting is switched on in Settings.
  const canDraft = useUserSettings().data?.news_ai_enabled === true;

  const canSubmit = Boolean(front.trim() && back.trim()) && !create.isPending;

  const submit = () => {
    if (!canSubmit) return;
    create.mutate(
      {
        front: front.trim(),
        back: back.trim(),
        max_iterations: FLASHCARD_DEFAULT_ITERATIONS,
        ...(tags.length > 0 ? { tags } : {}),
      },
      {
        onSuccess: () => {
          setFront("");
          setBack("");
          generate.reset();
        },
      },
    );
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submit();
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
      <MarkdownField
        label="Back"
        className="quick-add-back"
        placeholder={canDraft ? "Answer — or let AI draft it" : "Answer"}
        value={back}
        onChange={setBack}
        maxLength={10000}
        rows={1}
        onSubmitShortcut={submit}
      />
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
      <label className="quick-add-tags">
        <span>Tags</span>
        <TagInput value={tags} onChange={setTags} suggestions={existingTags.data?.tags ?? []} />
      </label>
      <p className="quick-add-note">
        Steps (default {FLASHCARD_DEFAULT_ITERATIONS}) can be set after adding · Enter in Front or
        ⌘/Ctrl+Enter in Back to add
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
