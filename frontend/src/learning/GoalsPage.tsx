import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { useGoals } from "./queries";
import type { GoalSummary } from "./types";

const STEPS = [
  { title: "Discuss", text: "Talk the goal through with ChatGPT", who: "You + ChatGPT" },
  { title: "Map", text: "ChatGPT saves a draft; you accept it", who: "ChatGPT → you" },
  { title: "Learn", text: "Study skill by skill", who: "You" },
  { title: "Test", text: "Take the skill test; choices scored instantly", who: "You" },
  { title: "Evaluate", text: "Open answers scored by you or ChatGPT", who: "You or ChatGPT" },
];

function GoalCard({ goal }: { goal: GoalSummary }) {
  const percent = goal.skill_count
    ? Math.round((goal.completed_count / goal.skill_count) * 100)
    : 0;
  const badge = goal.status === "Draft" ? "Draft" : percent === 100 ? "Mastered" : "Learning";
  return (
    <li>
      <Link to={`/learn/goals/${goal.id}`} className="card goal-card">
        <span className="goal-card-head">
          <span className="goal-card-title">{goal.title}</span>
          <span className={`goal-badge is-${badge.toLowerCase()}`}>{badge}</span>
        </span>
        {goal.description ? <span className="muted goal-card-text">{goal.description}</span> : null}
        <span className="progress">
          <span className="progress-fill" style={{ width: `${percent}%` }} />
        </span>
        <span className="goal-card-stats">
          <span>
            {goal.completed_count}/{goal.skill_count} skills
          </span>
          {goal.awaiting_count ? (
            <span className="goal-card-waiting">{goal.awaiting_count} awaiting evaluation</span>
          ) : null}
          {goal.available_count ? <span>{goal.available_count} available</span> : null}
        </span>
      </Link>
    </li>
  );
}

export function GoalsPage() {
  const goals = useGoals();
  const drafts = goals.data?.items.filter((g) => g.status === "Draft") ?? [];

  return (
    <div className="page goals-page">
      <header className="page-header">
        <div className="page-title">
          <h1>Learning goals</h1>
          <span className="page-subtitle">
            Talk a goal through with ChatGPT, get a map of skills, then prove each one with a test.
          </span>
        </div>
      </header>

      {goals.isPending ? (
        <p className="loading">Loading goals…</p>
      ) : goals.error ? (
        <p className="error" role="alert">
          {goals.error.detail ?? "Could not load your goals."}
        </p>
      ) : (
        <>
          {drafts.length ? (
            <p className="card learning-notice" role="status">
              {drafts.length === 1
                ? `A learning map from ChatGPT is waiting for review: “${drafts[0]?.title ?? ""}”.`
                : `${drafts.length} learning maps from ChatGPT are waiting for review.`}
            </p>
          ) : null}
          {goals.data.items.length === 0 ? (
            <div className="card empty-state">
              <Icon name="goal" size={24} />
              <h2>No learning goals yet</h2>
              <p className="muted" style={{ margin: 0 }}>
                In ChatGPT, describe what you want to learn, for example “I want to understand
                Postgres internals, about 5 hours a week.” Once you agree on a map, ChatGPT saves it
                here as a draft for you to accept.
              </p>
            </div>
          ) : (
            <ul className="goal-grid">
              {goals.data.items.map((goal) => (
                <GoalCard key={goal.id} goal={goal} />
              ))}
            </ul>
          )}
        </>
      )}

      <section className="card goal-flow" aria-labelledby="goal-flow-title">
        <h2 id="goal-flow-title">How a goal flows</h2>
        <ol className="goal-steps">
          {STEPS.map((step, i) => (
            <li key={step.title} className={i === STEPS.length - 1 ? "is-last" : undefined}>
              <span className="goal-step-number">{i + 1}</span>
              <strong>{step.title}</strong>
              <span className="muted">{step.text}</span>
              <span className="goal-step-who">{step.who}</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
