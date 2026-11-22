import { useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { formatDay } from "./format";
import {
  useConfirmEvaluation,
  useEvaluations,
  useOverride,
  useSelfEvaluation,
  useSelfReview,
} from "./queries";
import type { EvaluationItem } from "./types";

function getCount(ticks: boolean[]): number {
  return ticks.filter(Boolean).length;
}

function ScoreMeter({ score, max, note }: { score: number; max: number; note: string }) {
  return (
    <div className="score-meter" aria-label={`Score ${score} of ${max}`}>
      <span className="score-meter-bars" aria-hidden="true">
        {Array.from({ length: max }, (_, i) => (
          <span key={i} className={i < score ? "is-on" : undefined} />
        ))}
      </span>
      <strong>
        {score} / {max}
      </strong>
      <span className="muted">{note}</span>
    </div>
  );
}

function EvaluationDetail({ item }: { item: EvaluationItem }) {
  const answer = item.answer;
  const rubric = answer.rubric ?? [];
  const chatgptTicks = answer.chatgpt_ticks;
  const isScoredByChatGPT = item.state === "scored_by_chatgpt" && chatgptTicks !== null;
  const [isOverriding, setOverriding] = useState(false);
  const [ticks, setTicks] = useState<boolean[]>(() =>
    chatgptTicks ? [...chatgptTicks] : rubric.map(() => false),
  );
  const [reason, setReason] = useState("");
  // Queued for ChatGPT: read-only until the user moves it to self-review.
  const isQueuedForChatGPT = item.state === "pending" && item.grader === "ChatGPT";
  const selfEvaluation = useSelfEvaluation();
  const selfReview = useSelfReview();
  const override = useOverride();
  const confirm = useConfirmEvaluation();
  const error = selfEvaluation.error ?? override.error ?? confirm.error ?? selfReview.error;
  const isBusy =
    selfEvaluation.isPending || override.isPending || confirm.isPending || selfReview.isPending;
  const isEditing = (!isScoredByChatGPT && !isQueuedForChatGPT) || isOverriding;
  const shown = isEditing ? ticks : (chatgptTicks ?? []);
  const score = getCount(shown);

  const isSameAsChatGPT =
    chatgptTicks !== null && ticks.every((tick, i) => tick === chatgptTicks[i]);
  const blocker = isOverriding
    ? isSameAsChatGPT
      ? "Change at least one tick to override."
      : !reason.trim()
        ? "Add a reason to save the override."
        : null
    : null;

  function toggle(index: number) {
    setTicks((prev) => prev.map((tick, i) => (i === index ? !tick : tick)));
  }

  return (
    <article className="card evaluation-detail" aria-label="Answer">
      <div className="evaluation-head">
        <span className="muted">
          {item.goal_title} · {item.skill_title}
        </span>
        <h2>{answer.prompt}</h2>
      </div>
      <div>
        <h3 className="evaluation-label">Your answer</h3>
        <p className="evaluation-answer">{answer.text}</p>
      </div>

      {isQueuedForChatGPT ? (
        <section className="evaluation-queued" aria-label="Queued for ChatGPT">
          <p className="evaluation-waiting">
            Queued for ChatGPT. Ask it to “evaluate my pending Learn answers”. To grade it yourself
            instead, switch this test to self-review.
          </p>
          <h3 className="evaluation-label">Rubric ChatGPT will score against</h3>
          <ul className="evaluation-rubric-preview">
            {rubric.map((text, i) => (
              <li key={i}>{text}</li>
            ))}
          </ul>
        </section>
      ) : null}

      {isScoredByChatGPT && chatgptTicks ? (
        <section className="evaluation-chatgpt" aria-label="ChatGPT's evaluation">
          <div className="evaluation-chatgpt-head">
            <strong>ChatGPT’s evaluation · locked</strong>
            <strong>
              {getCount(chatgptTicks)} / {rubric.length}
            </strong>
          </div>
          <ul>
            {rubric.map((text, i) => (
              <li key={i} className={chatgptTicks[i] ? "is-met" : "is-missed"}>
                <span className="evaluation-mark" aria-hidden="true">
                  <Icon name={chatgptTicks[i] ? "check" : "close"} size={12} />
                </span>
                <span>
                  {text}
                  <span className="visually-hidden">{chatgptTicks[i] ? ", met" : ", not met"}</span>
                </span>
              </li>
            ))}
          </ul>
          {answer.feedback ? <p>Feedback: {answer.feedback}</p> : null}
        </section>
      ) : null}

      {isEditing ? (
        <fieldset className="evaluation-rubric">
          <legend>
            {isOverriding
              ? "Your ticks (starting from ChatGPT’s)"
              : "Tick each rubric point the answer covers"}
          </legend>
          {rubric.map((text, i) => (
            <label key={i}>
              <input type="checkbox" checked={ticks[i] ?? false} onChange={() => toggle(i)} />
              <span>{text}</span>
            </label>
          ))}
          {isOverriding ? (
            <label className="evaluation-reason">
              <span>Why do you disagree with ChatGPT? (required, saved with the override)</span>
              <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
          ) : null}
        </fieldset>
      ) : null}

      {error ? (
        <p className="error" role="alert">
          {error.detail ?? "Could not save the score."}
        </p>
      ) : null}

      <div className="evaluation-footer">
        {isQueuedForChatGPT ? (
          <span className="muted">Not scored yet</span>
        ) : (
          <ScoreMeter
            score={score}
            max={rubric.length}
            note={isEditing ? "from your ticks" : "from ChatGPT’s ticks"}
          />
        )}
        <div className="evaluation-actions">
          {isScoredByChatGPT && !isOverriding ? (
            <>
              <button type="button" className="secondary" onClick={() => setOverriding(true)}>
                Override
              </button>
              <button type="button" disabled={isBusy} onClick={() => confirm.mutate(answer.id)}>
                Confirm {getCount(chatgptTicks ?? [])}/{rubric.length}
              </button>
            </>
          ) : null}
          {isOverriding ? (
            <>
              <button
                type="button"
                className="secondary"
                onClick={() => {
                  setOverriding(false);
                  setTicks(chatgptTicks ? [...chatgptTicks] : ticks);
                  setReason("");
                }}
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={Boolean(blocker) || isBusy}
                onClick={() => override.mutate({ answerId: answer.id, ticks, reason })}
              >
                Save override · {score}/{rubric.length}
              </button>
            </>
          ) : null}
          {isQueuedForChatGPT ? (
            <button
              type="button"
              className="secondary"
              disabled={isBusy}
              onClick={() => selfReview.mutate(item.skill_attempt_id)}
            >
              Review it myself instead
            </button>
          ) : null}
          {!isScoredByChatGPT && !isQueuedForChatGPT ? (
            <button
              type="button"
              disabled={isBusy}
              onClick={() => selfEvaluation.mutate({ answerId: answer.id, ticks })}
            >
              Save score · {score}/{rubric.length}
            </button>
          ) : null}
        </div>
      </div>
      {blocker ? <p className="muted evaluation-blocker">{blocker}</p> : null}
    </article>
  );
}

function getItemLabel(item: EvaluationItem): string {
  if (item.state === "scored_by_chatgpt") return "Scored by ChatGPT";
  return item.grader === "ChatGPT" ? "Queued for ChatGPT" : "Self-review";
}

export function EvaluatePage() {
  const evaluations = useEvaluations();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const items = evaluations.data?.items ?? [];
  const selected = items.find((i) => i.answer.id === selectedId) ?? items[0];

  return (
    <div className="page evaluate-page">
      <header className="page-header">
        <div className="page-title">
          <h1>Evaluate</h1>
          <span className="page-subtitle">
            Open answers waiting for a score. The score is always the number of rubric points
            ticked.
          </span>
        </div>
      </header>
      {evaluations.isPending ? (
        <p className="loading">Loading answers…</p>
      ) : evaluations.error ? (
        <p className="error" role="alert">
          {evaluations.error.detail ?? "Could not load answers."}
        </p>
      ) : items.length === 0 ? (
        <div className="card empty-state">
          <Icon name="evaluate" size={24} />
          <h2>Nothing to evaluate</h2>
          <p className="muted" style={{ margin: 0 }}>
            Open answers from your skill tests show up here until they are scored.{" "}
            <Link to="/learn">Go to your goals</Link>.
          </p>
        </div>
      ) : (
        <div className="evaluate-layout">
          <ul className="evaluation-queue" aria-label="Queue">
            {items.map((item) => (
              <li key={item.answer.id}>
                <button
                  type="button"
                  className="card evaluation-queue-item"
                  aria-pressed={item.answer.id === selected?.answer.id}
                  onClick={() => setSelectedId(item.answer.id)}
                >
                  <span className="evaluation-queue-top">
                    <span className="muted">{item.goal_title}</span>
                    <span
                      className={`evaluation-pill is-${item.state === "pending" ? (item.grader === "ChatGPT" ? "queued" : "self") : "scored"}`}
                    >
                      {getItemLabel(item)}
                    </span>
                  </span>
                  <strong>{item.skill_title}</strong>
                  <span className="muted">Submitted {formatDay(item.submitted_at)}</span>
                </button>
              </li>
            ))}
          </ul>
          {selected ? <EvaluationDetail key={selected.answer.id} item={selected} /> : null}
        </div>
      )}
    </div>
  );
}
