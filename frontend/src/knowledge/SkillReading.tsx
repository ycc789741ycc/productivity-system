import { Link } from "react-router-dom";

import { useMaterials, useSetMaterialRead } from "./queries";

/** A skill's reading list, to work through before its test (ADR 0012). */
export function SkillReading({ skillId }: { skillId: string }) {
  const materials = useMaterials({ learning_skill_id: skillId });
  const setRead = useSetMaterialRead();
  const items = materials.data?.items ?? [];
  if (materials.isPending || (items.length === 0 && !materials.error)) return null;

  const done = items.filter((m) => m.read_state === "read").length;
  return (
    <div className="skill-panel-section">
      <h3>
        Reading · {done} of {items.length} read
      </h3>
      {materials.error ? (
        <p className="error" role="alert">
          {materials.error.detail ?? "Could not load the reading list."}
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
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
