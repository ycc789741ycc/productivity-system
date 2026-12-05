import { useState } from "react";
import { Link } from "react-router-dom";

import { CitationLink, SkillReading } from "../knowledge";
import { formatDay, formatScore, getAttemptLine } from "./format";
import { useAttempts, useDeleteSkill } from "./queries";
import type { Attempt, Skill } from "./types";

interface Props {
  skill: Skill;
  skillsById: Map<string, Skill>;
  isDraft: boolean;
  onSelect: (skillId: string) => void;
  onDeleted: () => void;
}

const STATUS_CLASS: Record<Skill["status"], string> = {
  Completed: "skill-status is-completed",
  "Awaiting evaluation": "skill-status is-awaiting",
  Available: "skill-status is-available",
  Locked: "skill-status is-locked",
};

function AttemptRow({ attempt, index }: { attempt: Attempt; index: number }) {
  const [isOpen, setOpen] = useState(false);
  return (
    <li className="attempt-row">
      <button
        type="button"
        className="attempt-toggle"
        aria-expanded={isOpen}
        onClick={() => setOpen((v) => !v)}
      >
        <span>
          Attempt {index} · {formatDay(attempt.created_at)}
        </span>
        <span
          className={`attempt-result is-${attempt.status === "Passed" ? "passed" : attempt.status === "Failed" ? "failed" : "awaiting"}`}
        >
          {getAttemptLine(attempt)}
        </span>
      </button>
      {isOpen ? (
        <ol className="attempt-answers">
          {attempt.answers.map((answer) => (
            <li key={answer.id}>
              <span className="attempt-prompt">{answer.prompt}</span>
              {answer.kind === "Choice" ? (
                <span className="muted">
                  {answer.points ? "Correct" : "Wrong"}: “
                  {answer.options?.[answer.chosen_option_index ?? -1] ?? "—"}”
                  {answer.points
                    ? ""
                    : ` (answer: “${answer.options?.[answer.correct_option_index ?? -1] ?? "—"}”)`}
                </span>
              ) : (
                <span className="muted">
                  {answer.points === null
                    ? attempt.status === "Awaiting evaluation"
                      ? "Open answer waiting for a score"
                      : "Not scored: the auto-graded questions had already failed the test"
                    : `Open answer ${answer.points}/${answer.max_points}, scored by ${answer.evaluated_by === "ChatGPT" ? "ChatGPT" : "you"}`}
                  {answer.override_reason ? ` (overrode ChatGPT: ${answer.override_reason})` : ""}
                  {answer.feedback ? `. ${answer.feedback}` : ""}
                </span>
              )}
              {answer.citation && answer.points !== null && answer.points < answer.max_points ? (
                <CitationLink citation={answer.citation} prefix="Review" hasExcerpt />
              ) : null}
            </li>
          ))}
        </ol>
      ) : null}
    </li>
  );
}

function DeleteSkill({
  skill,
  isLast,
  onDeleted,
}: {
  skill: Skill;
  isLast: boolean;
  onDeleted: () => void;
}) {
  const remove = useDeleteSkill();
  const [isConfirming, setConfirming] = useState(false);
  if (isLast) {
    return <p className="side-note">This is the goal’s only skill: delete the goal instead.</p>;
  }
  return (
    <div className="skill-panel-delete">
      {isConfirming ? (
        <>
          <p className="side-note">
            Deletes this skill’s test and {skill.attempt_count} attempt
            {skill.attempt_count === 1 ? "" : "s"}. Skills that require it no longer do. Its reading
            stays in your library.
          </p>
          <div className="row">
            <button
              type="button"
              className="danger-solid"
              disabled={remove.isPending}
              onClick={() => remove.mutate(skill.id, { onSuccess: onDeleted })}
            >
              {remove.isPending ? "Deleting…" : "Delete skill"}
            </button>
            <button type="button" className="secondary" onClick={() => setConfirming(false)}>
              Cancel
            </button>
          </div>
        </>
      ) : (
        <button type="button" className="danger" onClick={() => setConfirming(true)}>
          Delete skill
        </button>
      )}
      {remove.error ? (
        <p role="alert" className="error">
          {remove.error.detail ?? "Could not delete the skill."}
        </p>
      ) : null}
    </div>
  );
}

export function SkillPanel({ skill, skillsById, isDraft, onSelect, onDeleted }: Props) {
  const attempts = useAttempts(skill.attempt_count > 0 ? skill.id : undefined);
  const missing = skill.prerequisite_ids
    .map((id) => skillsById.get(id))
    .filter((s): s is Skill => Boolean(s) && s!.status !== "Completed");
  const latest = skill.latest_attempt;
  const total = attempts.data?.items.length ?? 0;

  return (
    <aside className="card skill-panel" aria-label="Skill details">
      <div className="skill-panel-head">
        <span className="skill-panel-kicker">Skill</span>
        <h2>{skill.title}</h2>
        <span className={STATUS_CLASS[skill.status]}>{skill.status}</span>
      </div>
      {skill.description ? <p className="skill-panel-text">{skill.description}</p> : null}

      <div className="skill-panel-section">
        <h3>Prerequisites</h3>
        {skill.prerequisite_ids.length === 0 ? (
          <span className="muted">None · a starting skill</span>
        ) : (
          <ul className="skill-prereqs">
            {skill.prerequisite_ids.map((id) => {
              const prereq = skillsById.get(id);
              if (!prereq) return null;
              const isDone = prereq.status === "Completed";
              return (
                <li key={id}>
                  <button type="button" className="skill-prereq" onClick={() => onSelect(id)}>
                    <span>{prereq.title}</span>
                    <span className={isDone ? "skill-prereq-state is-done" : "skill-prereq-state"}>
                      {isDone
                        ? "✓ Passed"
                        : prereq.status === "Awaiting evaluation"
                          ? "Awaiting evaluation"
                          : "Not passed"}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <SkillReading skillId={skill.id} />

      <div className="skill-panel-section skill-test-box">
        <h3>Skill test</h3>
        <span>
          {skill.choice_question_count} auto-graded · {skill.open_question_count} open-ended · pass
          at 70% of {skill.max_points} points
        </span>
        <span className="muted">{latest ? getAttemptLine(latest) : "Not attempted yet"}</span>
        {skill.best_points !== null ? (
          <span className="muted">Best: {formatScore(skill.best_points, skill.max_points)}</span>
        ) : null}
      </div>

      {total > 0 ? (
        <div className="skill-panel-section">
          <h3>Attempts · newest first</h3>
          <ul className="attempt-list">
            {attempts.data!.items.map((attempt, i) => (
              <AttemptRow key={attempt.id} attempt={attempt} index={total - i} />
            ))}
          </ul>
        </div>
      ) : null}

      <div className="skill-panel-actions">
        {isDraft ? (
          <p className="muted">Accept the map to start learning.</p>
        ) : skill.status === "Locked" ? (
          <>
            <button type="button" disabled>
              Take test
            </button>
            <p className="muted">Pass {missing.map((s) => s.title).join(" and ")} first.</p>
          </>
        ) : skill.status === "Awaiting evaluation" ? (
          <>
            <Link to="/learn/evaluate" className="button">
              Open in Evaluate
            </Link>
            <p className="muted">
              {latest?.grader === "ChatGPT"
                ? "ChatGPT scores it when you ask it to “evaluate my pending Learn answers”. To grade it yourself instead, switch it to self-review in Evaluate. Skills that depend on this one stay locked until then."
                : "Score it against the rubric in Evaluate."}
            </p>
          </>
        ) : (
          <>
            <Link
              to={`/learn/skills/${skill.id}/test`}
              className={skill.status === "Completed" ? "button secondary" : "button"}
            >
              {skill.status === "Completed" || latest?.status === "Failed"
                ? "Retake test"
                : "Take test"}
            </Link>
            <p className="muted">
              {skill.status === "Completed"
                ? "A retake puts this skill back into evaluation until the new attempt is scored."
                : "Passing the test completes the skill and unlocks what depends on it."}
            </p>
          </>
        )}
      </div>
      <DeleteSkill skill={skill} isLast={skillsById.size <= 1} onDeleted={onDeleted} />
    </aside>
  );
}
