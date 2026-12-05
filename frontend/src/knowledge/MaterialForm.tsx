import { useState, type FormEvent } from "react";

import type { ApiError } from "../api/client";
import { MarkdownField } from "../markdown";
import type { Material, MaterialInput } from "./types";

interface Props {
  material?: Material;
  heading: string;
  isPending: boolean;
  error: ApiError | null;
  onSubmit: (input: MaterialInput) => void;
  onCancel: () => void;
}

/** One source per line: a URL, optionally followed by a title. */
function parseSources(text: string): MaterialInput["sources"] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [url = "", ...title] = line.split(/\s+/);
      return { url, title: title.join(" ") || null };
    });
}

function formatSources(material?: Material): string {
  return (material?.sources ?? []).map((s) => (s.title ? `${s.url} ${s.title}` : s.url)).join("\n");
}

function parseTags(text: string): string[] {
  return text
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
}

export function MaterialForm({ material, heading, isPending, error, onSubmit, onCancel }: Props) {
  const [title, setTitle] = useState(material?.title ?? "");
  const [body, setBody] = useState(material?.body ?? "");
  const [tags, setTags] = useState(material?.tags.join(", ") ?? "");
  const [sources, setSources] = useState(formatSources(material));

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (!title.trim()) return;
    onSubmit({
      title: title.trim(),
      body: body.trim() ? body : null,
      tags: parseTags(tags),
      sources: parseSources(sources),
    });
  };

  return (
    <form className="card material-form" onSubmit={submit} aria-label={heading}>
      <h2>{heading}</h2>
      <label>
        <span>Title</span>
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200}
          required
        />
      </label>
      <MarkdownField
        label="Body"
        value={body}
        onChange={setBody}
        maxLength={100_000}
        rows={14}
        placeholder="Organise it under ## headings so tickets and tests can point at a section."
        onSubmitShortcut={submit}
      />
      <label>
        <span>Sources</span>
        <textarea
          value={sources}
          onChange={(e) => setSources(e.target.value)}
          rows={3}
          placeholder="https://www.postgresql.org/docs/current/mvcc.html Postgres docs: MVCC"
        />
        <span className="field-hint">One per line: a URL, then an optional title.</span>
      </label>
      <label>
        <span>Tags</span>
        <input
          type="text"
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          placeholder="postgres, performance"
        />
      </label>
      {error ? (
        <p role="alert" className="error">
          {error.detail ?? "Could not save the material."}
        </p>
      ) : null}
      <div className="row">
        <button type="submit" disabled={isPending || !title.trim()}>
          {isPending ? "Saving…" : "Save"}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
