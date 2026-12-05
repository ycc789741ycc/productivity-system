import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { CitationLink } from "../knowledge";
import { useCreateAttempt, useSkillTest } from "./queries";
import type { Grader, SkillTest } from "./types";

interface Draft {
  chosen: Record<string, number>;
  texts: Record<string, string>;
  grader: Grader;
}

function TestForm({ test }: { test: SkillTest }) {
  const navigate = useNavigate();
  const submit = useCreateAttempt(test.learning_skill_id);
  const [draft, setDraft] = useState<Draft>({ chosen: {}, texts: {}, grader: "ChatGPT" });
  const hasOpen = test.questions.some((q) => q.kind === "Open");
  const missing = test.questions.filter((q) =>
    q.kind === "Choice" ? draft.chosen[q.id] === undefined : !draft.texts[q.id]?.trim(),
  ).length;

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (missing) return;
    submit.mutate(
      {
        grader: draft.grader,
        answers: test.questions.map((q) =>
          q.kind === "Choice"
            ? { question_id: q.id, chosen_option_index: draft.chosen[q.id] }
            : { question_id: q.id, text: draft.texts[q.id] },
        ),
      },
      {
        onSuccess: (attempt) => {
          const notice =
            attempt.status === "Passed"
              ? `${test.title} passed with ${attempt.points}/${attempt.max_points}.`
              : attempt.status === "Failed"
                ? `${test.title} failed with ${attempt.points}/${attempt.max_points}. Review the material and retake it when ready.`
                : `${test.title} submitted. The open answer is queued for ${attempt.grader === "ChatGPT" ? "ChatGPT" : "your review"}.`;
          navigate(`/learn/goals/${test.learning_goal_id}`, { state: { notice } });
        },
      },
    );
  }

  return (
    <form className="skill-test-form" onSubmit={onSubmit}>
      {test.questions.map((question, index) => (
        <fieldset key={question.id} className="card skill-question">
          <legend>
            <span className="skill-question-kicker">
              Question {index + 1} ·{" "}
              {question.kind === "Choice"
                ? "auto-graded"
                : `open-ended · ${question.rubric?.length ?? 0} points`}
            </span>
            <span className="skill-question-prompt">{question.prompt}</span>
            {question.citation ? (
              <CitationLink citation={question.citation} prefix="Draws on" />
            ) : null}
          </legend>
          {question.kind === "Choice" ? (
            <div className="skill-options">
              {question.options?.map((option, i) => (
                <label key={i} className="skill-option">
                  <input
                    type="radio"
                    name={question.id}
                    checked={draft.chosen[question.id] === i}
                    onChange={() =>
                      setDraft((d) => ({ ...d, chosen: { ...d.chosen, [question.id]: i } }))
                    }
                  />
                  <span>{option}</span>
                </label>
              ))}
            </div>
          ) : (
            <>
              <label className="visually-hidden" htmlFor={`answer-${question.id}`}>
                Your answer
              </label>
              <textarea
                id={`answer-${question.id}`}
                rows={5}
                value={draft.texts[question.id] ?? ""}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, texts: { ...d.texts, [question.id]: e.target.value } }))
                }
                placeholder="Write your answer"
              />
              <p className="muted skill-rubric">Scored on: {question.rubric?.join(" · ")}</p>
            </>
          )}
        </fieldset>
      ))}

      {hasOpen ? (
        <fieldset className="card skill-grader">
          <legend>Who grades this test’s open answers?</legend>
          {(
            [
              [
                "ChatGPT",
                "ChatGPT via MCP",
                "Scored when you next ask ChatGPT to evaluate. You can confirm or override.",
              ],
              ["Self", "Me (self-review)", "Score it against the rubric in Evaluate."],
            ] as const
          ).map(([value, title, text]) => (
            <label
              key={value}
              className={
                draft.grader === value ? "skill-grader-option is-on" : "skill-grader-option"
              }
            >
              <input
                type="radio"
                name="grader"
                checked={draft.grader === value}
                onChange={() => setDraft((d) => ({ ...d, grader: value }))}
              />
              <span>
                <strong>{title}</strong>
                <span className="muted">{text}</span>
              </span>
            </label>
          ))}
        </fieldset>
      ) : null}

      {submit.error ? (
        <p className="error" role="alert">
          {submit.error.detail ?? "Could not submit the test."}
        </p>
      ) : null}
      <div className="skill-test-footer">
        <span className="muted">
          {missing
            ? `${missing} question${missing === 1 ? "" : "s"} left to answer.`
            : "Auto-graded answers are scored as soon as you submit."}
        </span>
        <button type="submit" disabled={missing > 0 || submit.isPending}>
          Submit test
        </button>
      </div>
    </form>
  );
}

export function SkillTestPage() {
  const { id } = useParams<{ id: string }>();
  const test = useSkillTest(id);

  if (test.isPending) return <p className="loading">Loading test…</p>;
  if (test.error) {
    return (
      <p className="error" role="alert">
        {test.error.detail ?? "Could not load the test."}
      </p>
    );
  }
  const data = test.data;
  const canTake = data.status === "Available" || data.status === "Completed";

  return (
    <div className="page skill-test-page">
      <header className="page-header">
        <div className="page-title">
          <Link to={`/learn/goals/${data.learning_goal_id}`} className="back-link">
            ‹ Skill tree
          </Link>
          <h1>{data.title} · skill test</h1>
          <span className="page-subtitle">
            {data.questions.length} questions · pass at 70% of {data.max_points} points
          </span>
        </div>
      </header>
      {canTake ? (
        <TestForm test={data} />
      ) : (
        <p className="card muted">
          {data.status === "Locked"
            ? "This skill is locked. Pass its prerequisites first."
            : "An attempt at this skill is waiting for evaluation."}
        </p>
      )}
    </div>
  );
}
