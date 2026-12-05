import { useState } from "react";
import { Link } from "react-router-dom";

import { LinkPicker } from "./LinkPicker";
import { useMaterials, useSetMaterialRead, useSetSkillLink } from "./queries";

/**
 * A skill's reading list: the materials to study before its test, and the
 * references its questions cite (ADR 0012).
 */
export function SkillReading({ skillId }: { skillId: string }) {
  const materials = useMaterials({ learning_skill_id: skillId });
  const setRead = useSetMaterialRead();
  const link = useSetSkillLink(skillId);
  const [isPicking, setPicking] = useState(false);
  const items = materials.data?.items ?? [];
  const done = items.filter((m) => m.read_state === "read").length;

  return (
    <div className="skill-panel-section">
      <div className="skill-reading-head">
        <h3>{items.length > 0 ? `Reading · ${done} of ${items.length} read` : "Reading"}</h3>
        <button
          type="button"
          className="ghost"
          onClick={() => setPicking((v) => !v)}
          aria-expanded={isPicking}
        >
          {isPicking ? "Close" : "Add material"}
        </button>
      </div>
      {isPicking ? (
        <LinkPicker
          linkedIds={new Set(items.map((m) => m.id))}
          onLink={(materialId) =>
            link.mutate({ materialId, isLinked: true }, { onSuccess: () => setPicking(false) })
          }
          isPending={link.isPending}
          error={link.error}
        />
      ) : null}
      {materials.isPending ? null : materials.error ? (
        <p className="error" role="alert">
          {materials.error.detail ?? "Could not load the reading list."}
        </p>
      ) : items.length === 0 ? (
        <p className="muted">
          No reading yet. Add a material from your library, or ask ChatGPT to write one for this
          skill, so its test has something to study.
        </p>
      ) : (
        <ul className="skill-reading">
          {items.map((m) => (
            <li key={m.id}>
              <input
                type="checkbox"
                checked={m.read_state === "read"}
                onChange={(e) => setRead.mutate({ id: m.id, isRead: e.target.checked })}
                disabled={setRead.isPending}
                aria-label={`Read ${m.title}`}
              />
              <Link to={`/knowledge/${m.id}`}>{m.title}</Link>
              {m.read_state === "updated" ? (
                <span className="badge material-state is-updated">Updated</span>
              ) : null}
              <button
                type="button"
                className="ghost link-remove"
                aria-label={`Remove ${m.title} from the reading list`}
                title="Remove from reading list"
                onClick={() => link.mutate({ materialId: m.id, isLinked: false })}
                disabled={link.isPending}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
