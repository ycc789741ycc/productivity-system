import { useMemo, useState } from "react";

import { Icon } from "../Icon";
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
import type { PeriodKind, ProgressUnit } from "./types";

interface Props {
  /** Injected in tests; defaults to the current time. */
  now?: Date;
}

export function ProgressPage({ now: nowProp }: Props) {
  const [kind, setKind] = useState<PeriodKind>("week");
  const [offset, setOffset] = useState(0);
  const [unit, setUnit] = useState<ProgressUnit>("tickets");
  // Fixed for the page's life so the period (and the query key) stay put.
  const [now] = useState(() => nowProp ?? new Date());

  const range = useMemo(() => getPeriod(kind, offset, now), [kind, offset, now]);
  const stats = useTicketStats(range.start, range.end);
  const relative = getRelativeName(kind, offset);
  const rangeLabel = formatPeriodRange(kind, range);
  const unitName = kind === "week" ? "week" : "month";

  const pickKind = (next: PeriodKind) => {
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
          </div>
          <div className="period-steps">
            <button
              type="button"
              className="secondary icon-button"
              aria-label={`Previous ${unitName}`}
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
              onClick={() => setOffset((o) => o + 1)}
            >
              <Icon name="chevronRight" />
            </button>
          </div>
        </div>
      </header>

      {stats.isPending ? (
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
            {unit === "hours" ? (
              <VelocityCard
                weeks={stats.data.weeks}
                velocity={stats.data.velocity_hours}
                capacity={stats.data.weekly_capacity_hours}
              />
            ) : (
              <DailyCard days={stats.data.days} unit={unit} />
            )}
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
            <GoalsCard goals={stats.data.goals} unit={unit} />
            {unit === "hours" ? <DailyCard days={stats.data.days} unit={unit} /> : null}
          </div>
          <p className="progress-footnote">
            {unit === "hours"
              ? "Estimated hours, not clock hours. Only estimated tickets without subtasks count. "
              : "Tickets without subtasks count; a parent's progress shows under Goals. "}
            A ticket belongs to the period of its due date, or its start date without one.
          </p>
        </>
      )}
    </div>
  );
}
