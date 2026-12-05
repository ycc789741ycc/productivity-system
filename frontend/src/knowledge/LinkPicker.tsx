import { useDeferredValue, useState } from "react";
import { Link } from "react-router-dom";

import type { ApiError } from "../api/client";
import { useMaterials } from "./queries";

interface Props {
  /** Already linked, so not offered again. */
  linkedIds: Set<string>;
  onLink: (materialId: string) => void;
  isPending: boolean;
  error: ApiError | null;
}

/** Searches the library and offers materials to link to a ticket or skill. */
export function LinkPicker({ linkedIds, onLink, isPending, error }: Props) {
  const [query, setQuery] = useState("");
  const q = useDeferredValue(query.trim());
  const results = useMaterials({ q: q || undefined, limit: 8 });
  const candidates = results.data?.items.filter((m) => !linkedIds.has(m.id)) ?? [];

  return (
    <div className="link-picker">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search your materials"
        aria-label="Search materials to link"
        autoFocus
      />
      {results.isPending ? (
        <p className="muted">Searching…</p>
      ) : candidates.length === 0 ? (
        <p className="muted">
          No materials to link. <Link to="/knowledge/new">Add one</Link>
        </p>
      ) : (
        <ul className="link-picker-results">
          {candidates.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                className="ghost"
                onClick={() => onLink(m.id)}
                disabled={isPending}
              >
                {m.title}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error ? (
        <p role="alert" className="error">
          {error.detail ?? "Could not link the material."}
        </p>
      ) : null}
    </div>
  );
}
