import { useDeferredValue, useState } from "react";

import { useMaterial, useMaterials } from "./queries";
import { getMaterialReference } from "./sections";

interface Props {
  /** Receives the Markdown link to insert, e.g. `[MVCC](material:<id>#the-xmin-horizon)`. */
  onPick: (markdown: string) => void;
}

/**
 * Inserts a `material:` link into a description. Saving the description links
 * the material to the ticket (ADR 0012).
 */
export function MaterialPicker({ onPick }: Props) {
  const [isOpen, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [pickedId, setPickedId] = useState<string | null>(null);
  const q = useDeferredValue(query.trim());
  const results = useMaterials({ q: q || undefined, limit: 8 }, { enabled: isOpen });
  const picked = useMaterial(pickedId ?? undefined);

  const close = () => {
    setOpen(false);
    setQuery("");
    setPickedId(null);
  };
  const insert = (markdown: string) => {
    onPick(markdown);
    close();
  };

  if (!isOpen) {
    return (
      <button type="button" className="ghost material-picker-open" onClick={() => setOpen(true)}>
        Insert material link
      </button>
    );
  }

  const m = picked.data;
  return (
    <div className="link-picker material-picker" role="group" aria-label="Insert material link">
      {pickedId === null ? (
        <>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search your materials"
            aria-label="Search materials to insert"
            autoFocus
          />
          <ul className="link-picker-results">
            {results.data?.items.map((item) => (
              <li key={item.id}>
                <button type="button" className="ghost" onClick={() => setPickedId(item.id)}>
                  {item.title}
                </button>
              </li>
            ))}
          </ul>
          {results.data?.items.length === 0 ? <p className="muted">No materials match.</p> : null}
        </>
      ) : !m ? (
        <p className="muted">Loading…</p>
      ) : (
        <ul className="link-picker-results">
          <li>
            <button
              type="button"
              className="ghost"
              onClick={() => insert(getMaterialReference(m.id, m.title))}
            >
              Whole material: {m.title}
            </button>
          </li>
          {m.sections.map((s) => (
            <li key={s.slug}>
              <button
                type="button"
                className="ghost"
                onClick={() =>
                  insert(getMaterialReference(m.id, `${m.title} § ${s.title}`, s.slug))
                }
              >
                § {s.title}
              </button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="secondary" onClick={close}>
        Cancel
      </button>
    </div>
  );
}
