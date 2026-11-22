import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Icon } from "../Icon";
import { formatSprintRange, useSprintOverview } from "../sprints";
import type { Sprint } from "../sprints";
import { formatPeriodRange, getPeriod, getPeriodDays, getRelativeName } from "./period";
import {
  AttentionCard,
  DailyCard,
  GoalsCard,
  PlanCard,
  PriorityCard,
  SummaryTiles,
  VelocityCard,
} from "./ProgressCards";
import { useTicketStats } from "./queries";
import { SlipCard } from "./SlipCard";
import { SprintForecastCard, SprintVelocityCard } from "./SprintCards";
import type { PeriodKind, ProgressUnit } from "./types";

/** Week and month go by date; a sprint by its own dates and tickets (ADR 0008). */
type ProgressKind = PeriodKind | "sprint";

function getSprintRelativeName(sprint: Sprint): string | null {
  if (sprint.status === "Active") return "This sprint";
  if (sprint.status === "Planned") return "Next sprint";
  return null;
}

interface Props {
  /** Injected in tests; defaults to the current time. */
  now?: Date;
}

export function ProgressPage({ now: nowProp }: Props) {
  const [searchParams] = useSearchParams();
  const [kind, setKind] = useState<ProgressKind>(() =>
    searchParams.get("period") === "sprint" ? "sprint" : "week",
  );
  const [offset, setOffset] = useState(0);
  const [unit, setUnit] = useState<ProgressUnit>(() => (kind === "sprint" ? "hours" : "tickets"));
  // Fixed for the page's life so the period (and the query key) stay put.
  const [now] = useState(() => nowProp ?? new Date());

  const overview = useSprintOverview();
  const sprints = overview.data?.history ?? [];
  const sprint = kind === "sprint" ? (sprints[sprints.length - 1 + offset] ?? null) : null;
  const dateKind: PeriodKind = kind === "month" ? "month" : "week";
  const range = useMemo(
    () =>
      sprint
        ? { start: new Date(sprint.start_at), end: new Date(sprint.end_at) }
        : getPeriod(dateKind, kind === "sprint" ? 0 : offset, now),
    [sprint, dateKind, kind, offset, now],
  );
  const stats = useTicketStats(range.start, range.end, {
    sprintId: sprint?.id ?? null,
    enabled: kind !== "sprint" || sprint !== null,
  });
  const relative = sprint ? getSprintRelativeName(sprint) : getRelativeName(dateKind, offset);
  const rangeLabel = sprint
    ? `Sprint ${sprint.number} · ${formatSprintRange(sprint)}`
    : formatPeriodRange(dateKind, range);
  const unitName = kind === "sprint" ? "sprint" : kind === "week" ? "week" : "month";
  const hasPrevious = kind !== "sprint" || sprints.length - 1 + offset > 0;
  const hasNext = kind !== "sprint" || offset < 0;

  const pickKind = (next: ProgressKind) => {
    setKind(next);
    setOffset(0);
  };

  const data = stats.data;
  const isEmpty =
    data !== undefined &&
    data.plan.planned_count === 0 &&
    data.current.done_count === 0 &&
    data.current.failed_count === 0;

  return (
    <div className="page progress-page">
      <header className="page-header">
        <div className="page-title">
          <h1>Progress</h1>
          <span className="page-subtitle">
            {relative ? `${relative} · ` : ""}
            {rangeLabel}
            {unit === "hours" ? " · in estimated hours" : ""}
          </span>
        </div>
        <div className="page-header-actions">
          <div className="segmented" role="group" aria-label="Unit">
            <button
              type="button"
              aria-pressed={unit === "tickets"}
              onClick={() => setUnit("tickets")}
            >
              Tickets
            </button>
            <button type="button" aria-pressed={unit === "hours"} onClick={() => setUnit("hours")}>
              Hours
            </button>
          </div>
          <div className="segmented" role="group" aria-label="Period">
            <button type="button" aria-pressed={kind === "week"} onClick={() => pickKind("week")}>
              Week
            </button>
            <button type="button" aria-pressed={kind === "month"} onClick={() => pickKind("month")}>
              Month
            </button>
            <button
              type="button"
              aria-pressed={kind === "sprint"}
              onClick={() => pickKind("sprint")}
            >
              Sprint
            </button>
          </div>
          <div className="period-steps">
            <button
              type="button"
              className="secondary icon-button"
              aria-label={`Previous ${unitName}`}
              disabled={!hasPrevious}
              onClick={() => setOffset((o) => o - 1)}
            >
              <Icon name="chevronLeft" />
            </button>
            {offset !== 0 ? (
              <button type="button" className="secondary" onClick={() => setOffset(0)}>
                This {unitName}
              </button>
            ) : null}
            <button
              type="button"
              className="secondary icon-button"
              aria-label={`Next ${unitName}`}
              disabled={!hasNext}
              onClick={() => setOffset((o) => o + 1)}
            >
              <Icon name="chevronRight" />
            </button>
          </div>
        </div>
      </header>

      {kind === "sprint" && !overview.isPending && sprint === null ? (
        <div className="card empty-state">
          <Icon name="sprint" size={24} />
          <h2>No sprints yet</h2>
          <p className="muted" style={{ margin: 0 }}>
            Start a sprint from the backlog. Its progress shows here, counted over the tickets in
            the sprint.
          </p>
          <Link to="/backlog" className="button">
            Go to the backlog
          </Link>
        </div>
      ) : stats.isPending ? (
        <p className="loading">Loading progress…</p>
      ) : stats.error ? (
        <p className="error" role="alert">
          {stats.error.detail ?? "Could not load progress."}
        </p>
      ) : isEmpty ? (
        <div className="card empty-state">
          <Icon name="progress" size={24} />
          <h2>Nothing in this {unitName}</h2>
          <p className="muted" style={{ margin: 0 }}>
            No tickets were scheduled or resolved {relative ? relative.toLowerCase() : "then"}.
            Tickets count toward the period of their due date, or their start date without one.
          </p>
        </div>
      ) : (
        <>
          <SummaryTiles stats={stats.data} unit={unit} />
          <PlanCard stats={stats.data} unit={unit} periodDays={getPeriodDays(range)} />
          <div className="progress-grid">
            {unit === "hours" && kind === "sprint" && overview.data ? (
              <SprintVelocityCard
                sprints={sprints}
                forecast={overview.data.forecast}
                weeklyCapacity={overview.data.weekly_capacity_hours}
              />
            ) : unit === "hours" ? (
              <VelocityCard
                weeks={stats.data.weeks}
                velocity={stats.data.velocity_hours}
                capacity={stats.data.weekly_capacity_hours}
              />
            ) : (
              <DailyCard days={stats.data.days} unit={unit} />
            )}
            {kind === "sprint" && overview.data ? (
              <SprintForecastCard
                forecast={overview.data.forecast}
                planned={overview.data.planned}
              />
            ) : null}
            <PriorityCard rows={stats.data.by_priority} unit={unit} />
            <AttentionCard
              items={stats.data.attention}
              unestimatedCount={
                unit === "hours"
                  ? stats.data.plan.planned_count - stats.data.plan.estimated_count
                  : 0
              }
              now={now}
            />
            <SlipCard slip={stats.data.slip} unit={unit} />
            <GoalsCard goals={stats.data.goals} unit={unit} />
            {unit === "hours" ? <DailyCard days={stats.data.days} unit={unit} /> : null}
          </div>
          <p className="progress-footnote">
            {unit === "hours"
              ? "Estimated hours, not clock hours. Only estimated tickets without subtasks count. "
              : "Tickets without subtasks count; a parent's progress shows under Goals. "}
            {kind === "sprint"
              ? "In Sprint view the plan is the sprint's tickets, whatever their dates."
              : "A ticket belongs to the period of its due date, or its start date without one."}
          </p>
        </>
      )}
    </div>
  );
}
