import type { UseQueryResult } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import type { ApiError } from "../api/client";
import { Icon } from "../Icon";
import { formatEstimate, formatHours } from "../tickets";
import { formatSprintRange, getCommitLoad, getNextSprintStart } from "./planning";
import {
  useCreateSprint,
  usePendingProposal,
  useSprintMembership,
  useSprintTickets,
  useStartSprint,
  useUpdateSprint,
} from "./queries";
import type { Forecast, Sprint, SprintOverview } from "./types";

interface Props {
  overview: UseQueryResult<SprintOverview, ApiError>;
  now: Date;
}

function getBarPercent(hours: number, scale: number): string {
  return `${Math.min(100, (hours / scale) * 100).toFixed(1)}%`;
}

export function SprintPlanPanel({ overview, now }: Props) {
  const create = useCreateSprint();
  const data = overview.data;

  if (overview.isPending) {
    return (
      <aside className="card sprint-plan" aria-label="Next sprint">
        <p className="loading">Loading sprints…</p>
      </aside>
    );
  }
  if (overview.error || !data) {
    return (
      <aside className="card sprint-plan" aria-label="Next sprint">
        <p className="error" role="alert">
          {overview.error?.detail ?? "Could not load sprints."}
        </p>
      </aside>
    );
  }

  if (!data.planned) {
    const latest = data.active ?? data.history.at(-1) ?? null;
    const start = getNextSprintStart(latest, now);
    const number = (latest?.number ?? 0) + 1;
    return (
      <aside className="card sprint-plan" aria-labelledby="plan-heading">
        <span className="section-label">Planning</span>
        <h2 id="plan-heading">No sprint planned</h2>
        <p className="muted">
          Sprint {number} would start{" "}
          {start.toLocaleDateString(undefined, {
            weekday: "short",
            month: "short",
            day: "numeric",
          })}{" "}
          and last {data.sprint_length_weeks === 1 ? "1 week" : `${data.sprint_length_weeks} weeks`}
          .
        </p>
        <button
          type="button"
          onClick={() => create.mutate({ start_at: start.toISOString() })}
          disabled={create.isPending}
        >
          {create.isPending ? "Planning…" : `Plan Sprint ${number}`}
        </button>
        {create.error ? (
          <p className="error" role="alert">
            {create.error.detail ?? create.error.message}
          </p>
        ) : null}
      </aside>
    );
  }

  return (
    <PlannedSprint
      sprint={data.planned}
      forecast={data.forecast}
      active={data.active}
      lengthWeeks={data.sprint_length_weeks}
      now={now}
    />
  );
}

interface PlannedProps {
  sprint: Sprint;
  forecast: Forecast;
  active: Sprint | null;
  lengthWeeks: number;
  now: Date;
}

function PlannedSprint({ sprint, forecast, active, lengthWeeks, now }: PlannedProps) {
  const tickets = useSprintTickets(sprint.id);
  const proposal = usePendingProposal(sprint.id);
  const update = useUpdateSprint(sprint.id);
  const start = useStartSprint();
  const membership = useSprintMembership();
  const [goal, setGoal] = useState<string | null>(null);

  const items = tickets.data ?? [];
  const load = getCommitLoad(items, forecast);
  const scale =
    Math.max(load.committedHours, forecast.forecast_hours ?? 0, forecast.high_hours ?? 0) * 1.15 ||
    1;
  const startsAt = new Date(sprint.start_at);
  const daysUntil = Math.ceil((startsAt.getTime() - now.getTime()) / 86_400_000);
  const goalText = goal ?? sprint.goal ?? "";
  const error = update.error ?? start.error ?? membership.error;

  function saveGoal() {
    if (goal === null || goal === (sprint.goal ?? "")) return;
    update.mutate({ goal: goal.trim() || null }, { onSuccess: () => setGoal(null) });
  }

  let verdict: string;
  if (load.forecastHours === null) {
    verdict = "No forecast yet: set a weekly capacity in Settings, or close three sprints.";
  } else if (load.state === "over") {
    verdict = `Over by ${formatHours(load.committedHours - load.forecastHours)}. Unfinished work carries into the next sprint.`;
  } else if (load.state === "tight") {
    verdict = "Above the forecast but within your usual range. No slack this sprint.";
  } else {
    verdict = `${formatHours(load.forecastHours - load.committedHours)} of slack left.`;
  }

  return (
    <aside className="card sprint-plan" aria-labelledby="plan-heading">
      <div className="sprint-plan-head">
        <div className="page-title">
          <span className="section-label">Planning</span>
          <h2 id="plan-heading">Sprint {sprint.number}</h2>
          <span className="muted">
            {formatSprintRange(sprint)} · {lengthWeeks === 1 ? "1 week" : `${lengthWeeks} weeks`}
          </span>
        </div>
        <span className="sprint-chip">
          {daysUntil <= 0
            ? "Ready to start"
            : daysUntil === 1
              ? "Starts tomorrow"
              : `Starts in ${daysUntil} days`}
        </span>
      </div>

      <label>
        <span>Sprint goal</span>
        <input
          type="text"
          maxLength={200}
          value={goalText}
          placeholder="What should this sprint achieve?"
          onChange={(e) => setGoal(e.target.value)}
          onBlur={saveGoal}
          onKeyDown={(e) => {
            if (e.key === "Enter") saveGoal();
          }}
        />
      </label>

      <div className="sprint-load">
        <div className="sprint-load-head">
          <strong>Committed {formatHours(load.committedHours)}</strong>
          <Link to="/progress?period=sprint">
            Forecast {load.forecastHours === null ? "—" : formatHours(load.forecastHours)} ›
          </Link>
        </div>
        <div
          className="sprint-load-bar"
          role="img"
          aria-label={`${formatHours(load.carriedHours)} carried over and ${formatHours(load.pulledHours)} pulled in, against a forecast of ${load.forecastHours === null ? "nothing" : formatHours(load.forecastHours)}`}
        >
          <div
            className="plan-seg is-carried"
            style={{ width: getBarPercent(load.carriedHours, scale) }}
          />
          <div
            className={load.state === "over" ? "sprint-load-pulled is-over" : "sprint-load-pulled"}
            style={{ width: getBarPercent(load.pulledHours, scale) }}
          />
          {load.forecastHours !== null ? (
            <div
              className="sprint-load-marker"
              style={{ left: getBarPercent(load.forecastHours, scale) }}
            />
          ) : null}
        </div>
        <div className="legend">
          <span className="legend-item">
            <span className="legend-dot plan-seg is-carried" aria-hidden="true" />
            Carried {formatHours(load.carriedHours)}
          </span>
          <span className="legend-item">
            <span className="legend-dot sprint-load-pulled" aria-hidden="true" />
            Pulled {formatHours(load.pulledHours)}
          </span>
          {forecast.velocity_hours !== null ? (
            <span className="legend-item">
              <span className="legend-line is-velocity" aria-hidden="true" />
              {forecast.basis === "history" ? "Velocity" : "Capacity"}{" "}
              {formatHours(forecast.velocity_hours)}
            </span>
          ) : null}
        </div>
        <p className={load.state === "over" ? "plan-note is-warning" : "plan-note"}>{verdict}</p>
        {sprint.capacity_adjustment_hours !== null ? (
          <div className="progress-note sprint-adjustment">
            <span>
              Adjusted {sprint.capacity_adjustment_hours > 0 ? "+" : ""}
              {formatHours(sprint.capacity_adjustment_hours)} for this sprint
              {sprint.capacity_adjustment_note ? `: ${sprint.capacity_adjustment_note}` : ""}
            </span>
            <button
              type="button"
              className="ghost"
              onClick={() => update.mutate({ capacity_adjustment_minutes: null })}
              disabled={update.isPending}
            >
              Remove
            </button>
          </div>
        ) : (
          <p className="progress-note">
            Based on your sprint history only. Expecting meetings, email or work from other tools?
            Ask ChatGPT to plan this sprint; its adjustment applies to this sprint only.
          </p>
        )}
        {proposal.data ? (
          <Link to="/backlog/proposal" className="sprint-proposal-link">
            <Icon name="sparkle" />
            ChatGPT sent a plan for Sprint {sprint.number}. Review it
          </Link>
        ) : null}
      </div>

      {tickets.isPending ? (
        <p className="loading">Loading tickets…</p>
      ) : items.length === 0 ? (
        <p className="muted">Pull tickets in from the backlog.</p>
      ) : (
        <ul className="sprint-plan-tickets">
          {items.map((t) => (
            <li key={t.id}>
              <div className="sprint-plan-ticket">
                <Link to={`/tickets/${t.id}`}>{t.title}</Link>
                {t.is_carried_over ? (
                  <span className="muted">Carried from the last sprint</span>
                ) : null}
              </div>
              <span className="muted">
                {t.estimate_minutes === null ? "No estimate" : formatEstimate(t.estimate_minutes)}
              </span>
              <button
                type="button"
                className="ghost icon-button"
                aria-label={`Return ${t.title} to the backlog`}
                disabled={membership.isPending}
                onClick={() =>
                  membership.mutate({ sprintId: sprint.id, ticketId: t.id, isInSprint: false })
                }
              >
                <Icon name="close" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {error ? (
        <p className="error" role="alert">
          {error.detail ?? error.message}
        </p>
      ) : null}

      <button
        type="button"
        className="dark large"
        disabled={active !== null || start.isPending}
        onClick={() => start.mutate(sprint.id)}
      >
        {start.isPending ? "Starting…" : `Start Sprint ${sprint.number}`}
      </button>
      <p className="muted sprint-plan-foot">
        {active
          ? `Sprint ${active.number} is still running. Close it first; its unfinished tickets move in here.`
          : "Starting records what you committed to and the forecast, for later comparison."}{" "}
        Sprint length: {lengthWeeks === 1 ? "1 week" : `${lengthWeeks} weeks`} ·{" "}
        <Link to="/settings#sprints">change in Settings</Link>
      </p>
    </aside>
  );
}
