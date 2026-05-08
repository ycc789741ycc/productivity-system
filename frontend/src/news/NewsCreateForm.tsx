import { useState, type FormEvent } from "react";

import { useCreateNewsSubscription } from "./queries";

interface Props {
  onCreated?: () => void;
}

const DEFAULT_MAX_ARTICLES = 20;

export function NewsCreateForm({ onCreated }: Props) {
  const [name, setName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [maxArticles, setMaxArticles] = useState<number>(DEFAULT_MAX_ARTICLES);
  const create = useCreateNewsSubscription();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    const trimmedUrl = sourceUrl.trim();
    if (!trimmedName || !trimmedUrl) return;
    create.mutate(
      { name: trimmedName, source_url: trimmedUrl, max_articles: maxArticles },
      {
        onSuccess: () => {
          setName("");
          setSourceUrl("");
          setMaxArticles(DEFAULT_MAX_ARTICLES);
          onCreated?.();
        },
      },
    );
  }

  return (
    <form className="card" onSubmit={handleSubmit} aria-label="Add news subscription">
      <h2>Add subscription</h2>
      <label>
        <span>Name</span>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="My favorite blog"
          required
          maxLength={200}
        />
      </label>
      <label>
        <span>Source URL</span>
        <input
          type="url"
          value={sourceUrl}
          onChange={(e) => setSourceUrl(e.target.value)}
          placeholder="https://example.com/blog"
          required
        />
      </label>
      <label>
        <span>Top K (most-recent articles to fetch)</span>
        <input
          type="number"
          min={1}
          max={200}
          value={maxArticles}
          onChange={(e) => setMaxArticles(Number(e.target.value) || DEFAULT_MAX_ARTICLES)}
        />
      </label>
      {create.error ? (
        <div className="error" role="alert">
          {create.error.detail ?? create.error.message}
        </div>
      ) : null}
      <div className="row">
        <button type="submit" disabled={create.isPending}>
          {create.isPending ? "Adding…" : "Add subscription"}
        </button>
      </div>
    </form>
  );
}
