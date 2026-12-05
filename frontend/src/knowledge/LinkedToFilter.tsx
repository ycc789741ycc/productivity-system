import { useGoal, useGoals } from "../learning/queries";
import { useTicketList } from "../tickets/queries";
import { getTicketOptions } from "./linkedTo";

export interface LinkedTo {
  /** A project: the ticket and its subtasks. */
  projectId: string | null;
  goalId: string | null;
  skillId: string | null;
}

interface Props {
  value: LinkedTo;
  onChange: (value: LinkedTo) => void;
}

const NONE: LinkedTo = { projectId: null, goalId: null, skillId: null };

/** Narrows the library to a project's materials or a learning goal's (or skill's) reading. */
export function LinkedToFilter({ value, onChange }: Props) {
  const tickets = useTicketList({ limit: 100, archived: "all" });
  const goals = useGoals();
  const goal = useGoal(value.goalId ?? undefined);
  const projects = getTicketOptions(tickets.data?.items ?? []);
  const selected = value.projectId
    ? `ticket:${value.projectId}`
    : value.goalId
      ? `goal:${value.goalId}`
      : "";

  const onScope = (scope: string) => {
    const [kind, id] = scope.split(":");
    if (kind === "ticket" && id) onChange({ ...NONE, projectId: id });
    else if (kind === "goal" && id) onChange({ ...NONE, goalId: id });
    else onChange(NONE);
  };

  return (
    <>
      <select
        className="linked-to-filter"
        aria-label="Linked to"
        value={selected}
        onChange={(e) => onScope(e.target.value)}
      >
        <option value="">Linked to anything</option>
        <optgroup label="Projects and tickets">
          {projects.map((p) => (
            <option key={p.id} value={`ticket:${p.id}`}>
              {" ".repeat(p.depth)}
              {p.label}
            </option>
          ))}
        </optgroup>
        <optgroup label="Learning goals">
          {(goals.data?.items ?? []).map((g) => (
            <option key={g.id} value={`goal:${g.id}`}>
              {g.title}
            </option>
          ))}
        </optgroup>
      </select>
      {value.goalId ? (
        <select
          className="linked-to-filter"
          aria-label="Skill"
          value={value.skillId ?? ""}
          onChange={(e) => onChange({ ...value, skillId: e.target.value || null })}
        >
          <option value="">All skills</option>
          {(goal.data?.skills ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.title}
            </option>
          ))}
        </select>
      ) : null}
    </>
  );
}
