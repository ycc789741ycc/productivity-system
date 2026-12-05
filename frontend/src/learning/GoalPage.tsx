import { useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { formatDay, formatScore, getAttemptLine } from "./format";
import { useAcceptGoal, useDeleteGoal, useGoal } from "./queries";
import { SkillPanel } from "./SkillPanel";
import { SkillTree } from "./SkillTree";
import type { Goal, Skill } from "./types";

type View = "tree" | "results";

/** The skill to show first: one to act on, else the first skill. */
function getDefaultSkillId(skills: Skill[]): string | null {
  const next =
    skills.find((s) => s.status === "Available") ??
    skills.find((s) => s.status === "Awaiting evaluation");
  return (next ?? skills[0])?.id ?? null;
}

function ResultsTable({ goal, onOpen }: { goal: Goal; onOpen: (id: string) => void }) {
  return (
    <section className="card skill-results" aria-label="Results">
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Skill</th>
              <th scope="col">Status</th>
              <th scope="col">Latest attempt</th>
              <th scope="col">Best</th>
              <th scope="col">Attempts</th>
              <th scope="col">Passed on</th>
            </tr>
          </thead>
          <tbody>
            {goal.skills.map((skill) => (
              <tr key={skill.id}>
                <td>
                  <button type="button" className="link-button" onClick={() => onOpen(skill.id)}>
                    {skill.title}
                  </button>
                </td>
                <td>{skill.status}</td>
                <td>{skill.latest_attempt ? getAttemptLine(skill.latest_attempt) : "—"}</td>
                <td>
                  {skill.best_points !== null
                    ? formatScore(skill.best_points, skill.max_points)
                    : "—"}
                </td>
                <td>{skill.attempt_count}</td>
                <td>{formatDay(skill.first_passed_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted skill-results-note">
        Each choice question is worth 1 point and each open question 1 point per rubric item. A test
        passes at 70%.
      </p>
    </section>
  );
}

function DraftBanner({ goal }: { goal: Goal }) {
  const navigate = useNavigate();
  const accept = useAcceptGoal();
  const remove = useDeleteGoal();
  const [isConfirmingDelete, setConfirmingDelete] = useState(false);
  const error = accept.error ?? remove.error;

  return (
    <div className="card learning-draft" role="region" aria-label="Draft map">
      <div>
        <strong>Draft from ChatGPT</strong>
        <p className="muted">
          Review the skills and their order. To change them, ask ChatGPT to revise the map. Accept
          it to start learning.
        </p>
        {error ? (
          <p className="error" role="alert">
            {error.detail ?? "Something went wrong."}
          </p>
        ) : null}
      </div>
      <div className="learning-draft-actions">
        {isConfirmingDelete ? (
          <>
            <span>Delete this goal and the reading written for it?</span>
            <button
              type="button"
              className="danger-solid"
              disabled={remove.isPending}
              onClick={() => remove.mutate(goal.id, { onSuccess: () => navigate("/learn") })}
            >
              Delete
            </button>
            <button type="button" className="secondary" onClick={() => setConfirmingDelete(false)}>
              Cancel
            </button>
          </>
        ) : (
          <>
            <button type="button" className="secondary" onClick={() => setConfirmingDelete(true)}>
              Delete
            </button>
            <button
              type="button"
              disabled={accept.isPending}
              onClick={() => accept.mutate(goal.id)}
            >
              Accept map
            </button>
          </>
        )}
      </div>
    </div>
  );
}

/** An accepted goal can be deleted too, with its tests and attempts. */
function DeleteGoal({ goal }: { goal: Goal }) {
  const navigate = useNavigate();
  const remove = useDeleteGoal();
  const [isConfirming, setConfirming] = useState(false);

  return (
    <div className="goal-delete">
      {isConfirming ? (
        <>
          <span>
            Delete “{goal.title}” with its {goal.skill_count} skills, tests and attempts? Reading
            written for this goal goes too, unless it is used elsewhere.
          </span>
          <button
            type="button"
            className="danger-solid"
            disabled={remove.isPending}
            onClick={() => remove.mutate(goal.id, { onSuccess: () => navigate("/learn") })}
          >
            {remove.isPending ? "Deleting…" : "Delete goal"}
          </button>
          <button type="button" className="secondary" onClick={() => setConfirming(false)}>
            Cancel
          </button>
        </>
      ) : (
        <button type="button" className="ghost" onClick={() => setConfirming(true)}>
          Delete goal
        </button>
      )}
      {remove.error ? (
        <p className="error" role="alert">
          {remove.error.detail ?? "Could not delete the goal."}
        </p>
      ) : null}
    </div>
  );
}

export function GoalPage() {
  const { id } = useParams<{ id: string }>();
  const goal = useGoal(id);
  const [view, setView] = useState<View>("tree");
  // A material's "Reading for" link opens the map on that skill.
  const [searchParams] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get("skill"));
  const location = useLocation();
  const [notice, setNotice] = useState<string | null>(
    () => (location.state as { notice?: string } | null)?.notice ?? null,
  );
  const skillsById = useMemo(
    () => new Map((goal.data?.skills ?? []).map((s) => [s.id, s])),
    [goal.data],
  );

  if (goal.isPending) return <p className="loading">Loading goal…</p>;
  if (goal.error) {
    return (
      <p className="error" role="alert">
        {goal.error.status === 404
          ? "This goal doesn't exist."
          : (goal.error.detail ?? "Could not load the goal.")}
      </p>
    );
  }

  const data = goal.data;
  const selected =
    (selectedId ? skillsById.get(selectedId) : undefined) ??
    skillsById.get(getDefaultSkillId(data.skills) ?? "");
  const percent = data.skill_count
    ? Math.round((data.completed_count / data.skill_count) * 100)
    : 0;

  return (
    <div className="page goal-page">
      <header className="page-header">
        <div className="page-title">
          <Link to="/learn" className="back-link">
            ‹ Goals
          </Link>
          <h1>{data.title}</h1>
          <span className="page-subtitle">
            {data.completed_count} of {data.skill_count} completed · {data.awaiting_count} awaiting
            evaluation · {data.available_count} available to learn next
          </span>
        </div>
        <div className="goal-progress" aria-label="Overall progress">
          <span className="muted">{percent}% of path complete</span>
          <span className="progress">
            <span className="progress-fill" style={{ width: `${percent}%` }} />
          </span>
        </div>
      </header>

      {notice ? (
        <div className="card learning-notice" role="status">
          <span>{notice}</span>
          <button
            type="button"
            className="ghost icon-button"
            aria-label="Dismiss"
            onClick={() => setNotice(null)}
          >
            ×
          </button>
        </div>
      ) : null}
      {data.status === "Draft" ? <DraftBanner goal={data} /> : <DeleteGoal goal={data} />}
      {data.description ? <p className="muted goal-description">{data.description}</p> : null}

      <div className="segmented" role="group" aria-label="View">
        <button type="button" aria-pressed={view === "tree"} onClick={() => setView("tree")}>
          Skill tree
        </button>
        <button type="button" aria-pressed={view === "results"} onClick={() => setView("results")}>
          Results
        </button>
      </div>

      {view === "tree" ? (
        <div className="goal-layout">
          <SkillTree
            skills={data.skills}
            selectedId={selected?.id ?? null}
            onSelect={setSelectedId}
          />
          {selected ? (
            <SkillPanel
              key={selected.id}
              skill={selected}
              skillsById={skillsById}
              isDraft={data.status === "Draft"}
              onSelect={setSelectedId}
              onDeleted={() => setSelectedId(null)}
            />
          ) : null}
        </div>
      ) : (
        <ResultsTable
          goal={data}
          onOpen={(skillId) => {
            setSelectedId(skillId);
            setView("tree");
          }}
        />
      )}
    </div>
  );
}
