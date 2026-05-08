import { useState, type FormEvent } from "react";

import { usePatchNewsSubscription } from "./queries";
import type { NewsSubscription } from "./types";

interface Props {
  subscription: NewsSubscription;
  onCancel: () => void;
  onSaved: () => void;
}

export function NewsEditForm({ subscription, onCancel, onSaved }: Props) {
  const [name, setName] = useState(subscription.name);
  const [maxArticles, setMaxArticles] = useState<number>(subscription.max_articles);
  const patch = usePatchNewsSubscription();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) return;
    // Send only the fields that actually changed; the backend's PATCH
    // semantics treat absent fields as "unchanged".
    const input: { name?: string; max_articles?: number } = {};
    if (trimmedName !== subscription.name) input.name = trimmedName;
    if (maxArticles !== subscription.max_articles) input.max_articles = maxArticles;
    if (!input.name && input.max_articles === undefined) {
      onCancel();
      return;
    }
    patch.mutate({ id: subscription.id, input }, { onSuccess: () => onSaved() });
  }

  return (
    <form className="card" onSubmit={handleSubmit} aria-label="Edit news subscription">
      <h2>Edit subscription</h2>
      <label>
        <span>Name</span>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          maxLength={200}
        />
      </label>
      <label>
        <span>Source URL (read-only)</span>
        <input type="url" value={subscription.source_url} readOnly disabled />
      </label>
      <label>
        <span>Top K (most-recent articles to fetch)</span>
        <input
          type="number"
          min={1}
          max={200}
          value={maxArticles}
          onChange={(e) => setMaxArticles(Number(e.target.value) || subscription.max_articles)}
        />
      </label>
      {patch.error ? (
        <div className="error" role="alert">
          {patch.error.detail ?? patch.error.message}
        </div>
      ) : null}
      <div className="row">
        <button type="submit" disabled={patch.isPending || !name.trim()}>
          {patch.isPending ? "Saving…" : "Save"}
        </button>
        <button type="button" className="secondary" onClick={onCancel} disabled={patch.isPending}>
          Cancel
        </button>
      </div>
    </form>
  );
}
