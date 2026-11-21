import { Link } from "react-router-dom";

import { PriorityBadge, formatEstimate, formatHours } from "../tickets";
import {
  formatAmount,
  formatCycle,
  formatDelta,
  formatPercent,
  getBarWidth,
  getPercent,
  getPlanValues,
} from "./metrics";
import type {
  AttentionItem,
  DayBucket,
  GoalProgress,
  PriorityBreakdown,
  ProgressUnit,
  TicketStats,
  WeekBucket,
} from "./types";

const BAR_AREA_PX = 160;

interface Kpi {
  label: string;
  value: string;
  sub: string;
  isWarning?: boolean;
}

function KpiGrid({ kpis }: { kpis: Kpi[] }) {
  return (
    <dl className="kpi-grid">
      {kpis.map((k) => (
        <div className={k.isWarning ? "kpi is-warning" : "kpi"} key={k.label}>
          <dt>{k.label}</dt>
          <dd>
            <span className="kpi-value">{k.value}</span>
            <span className="kpi-sub">{k.sub}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function SummaryTiles({ stats, unit }: { stats: TicketStats; unit: ProgressUnit }) {
  const { current, previous, plan, period_capacity_hours: capacity } = stats;
  if (unit === "tickets") {
    return (
      <KpiGrid
        kpis={[
          {
            label: "Completed",
            value: String(current.done_count),
            sub: `${formatDelta(current.done_count, previous.done_count, "tickets")} vs ${previous.done_count} the period before`,
          },
          {
            label: "Completion rate",
            value: formatPercent(
              getPercent(current.done_count, current.done_count + current.failed_count),
            ),
            sub: `${current.done_count} done · ${current.failed_count} failed`,
          },
          {
            label: "On time",
            value: formatPercent(getPercent(current.on_time_count, current.due_count)),
            sub: `${current.on_time_count} of ${current.due_count} with a due date`,
          },
          {
            label: "Median cycle time",
            value: formatCycle(current.median_cycle_hours),
            sub: "first Doing → Done",
          },
        ]}
      />
    );
  }
  const load = getPercent(plan.planned_hours, capacity);
  return (
    <KpiGrid
      kpis={[
        {
          label: "Delivered",
          value: formatHours(current.done_hours),
          sub: `${formatDelta(current.done_hours, previous.done_hours, "hours")} vs ${formatHours(previous.done_hours)} the period before`,
        },
        {
          label: "Load",
          value: formatPercent(load),
          sub:
            capacity === null
              ? "set a weekly capacity in Settings"
              : `${formatHours(plan.planned_hours)} planned · ${formatHours(capacity)} capacity`,
          isWarning: load !== null && load > 100,
        },
        {
          label: "Capacity used",
          value: formatPercent(getPercent(current.done_hours, capacity)),
          sub: capacity === null ? "no capacity set" : `of ${formatHours(capacity)}`,
        },
        {
          label: "Estimate coverage",
          value: formatPercent(getPercent(plan.estimated_count, plan.planned_count)),
          sub: `${plan.estimated_count} of ${plan.planned_count} planned tickets`,
        },
      ]}
    />
  );
}

export function PlanCard({
  stats,
  unit,
  periodDays,
}: {
  stats: TicketStats;
  unit: ProgressUnit;
  periodDays: number;
}) {
  const v = getPlanValues(stats.plan, unit);
  const capacity = unit === "hours" ? stats.period_capacity_hours : null;
  const velocity =
    unit === "hours" && stats.velocity_hours !== null
      ? (stats.velocity_hours * periodDays) / 7
      : null;
  const scale = Math.max(v.planned, capacity ?? 0, velocity ?? 0) * 1.1 || 1;
  const over = capacity !== null ? v.planned - capacity : null;
  const summary = `Planned ${formatAmount(v.planned, unit)}: ${formatAmount(v.done, unit)} done, ${formatAmount(v.failed, unit)} failed, ${formatAmount(v.carried, unit)} carried over.`;

  return (
    <section className="card" aria-labelledby="plan-heading">
      <div className="chart-card-head">
        <h2 id="plan-heading">{unit === "hours" ? "Load vs capacity" : "Planned vs delivered"}</h2>
        <span className={over !== null && over > 0 ? "plan-note is-warning" : "plan-note"}>
          {over !== null && over > 0
            ? `${formatHours(over)} over capacity`
            : `${formatAmount(v.planned, unit)} planned`}
        </span>
      </div>
      <div className="plan-chart" role="img" aria-label={summary}>
        <div className="plan-bar">
          <div className="plan-seg is-done" style={{ width: getBarWidth(v.done, scale) }} />
          <div className="plan-seg is-failed" style={{ width: getBarWidth(v.failed, scale) }} />
          <div className="plan-seg is-carried" style={{ width: getBarWidth(v.carried, scale) }} />
        </div>
        {capacity !== null ? (
          <div className="plan-marker is-capacity" style={{ left: getBarWidth(capacity, scale) }}>
            <span>Capacity {formatHours(capacity)}</span>
          </div>
        ) : null}
        {velocity !== null ? (
          <div className="plan-marker is-velocity" style={{ left: getBarWidth(velocity, scale) }}>
            <span>Velocity {formatHours(velocity)}</span>
          </div>
        ) : null}
      </div>
      <div className="legend">
        <span className="legend-item">
          <span className="legend-dot plan-seg is-done" aria-hidden="true" />
          Done {formatAmount(v.done, unit)}
        </span>
        <span className="legend-item">
          <span className="legend-dot plan-seg is-failed" aria-hidden="true" />
          Failed {formatAmount(v.failed, unit)}
        </span>
        <span className="legend-item">
          <span className="legend-dot plan-seg is-carried" aria-hidden="true" />
          Carried over {formatAmount(v.carried, unit)}
        </span>
        {v.unplanned > 0 ? (
          <span className="legend-item muted">
            + {formatAmount(v.unplanned, unit)} of unplanned work done
          </span>
        ) : null}
      </div>
    </section>
  );
}

function dayLabel(iso: string, count: number): string {
  const d = new Date(iso);
  return count <= 7
    ? d.toLocaleDateString(undefined, { weekday: "short" })
    : d.toLocaleDateString(undefined, { day: "numeric" });
}

export function DailyCard({ days, unit }: { days: DayBucket[]; unit: ProgressUnit }) {
  const valueOf = (d: DayBucket) =>
    unit === "hours"
      ? { done: d.done_hours, failed: d.failed_hours }
      : { done: d.done_count, failed: d.failed_count };
  const max = Math.max(1, ...days.map((d) => valueOf(d).done + valueOf(d).failed));
  const labelEvery = days.length <= 7 ? 1 : 5;
  const summary = days
    .map((d) => {
      const v = valueOf(d);
      return `${dayLabel(d.start, days.length)}: ${formatAmount(v.done, unit)} done, ${formatAmount(v.failed, unit)} failed`;
    })
    .join("; ");
  const columns = { gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` };

  return (
    <section className="card progress-card-wide" aria-labelledby="daily-heading">
      <div className="chart-card-head">
        <h2 id="daily-heading">Resolved per day</h2>
        <span className="legend-item">
          <span className="legend-dot plan-seg is-done" aria-hidden="true" />
          Done
        </span>
        <span className="legend-item">
          <span className="legend-dot plan-seg is-failed" aria-hidden="true" />
          Failed
        </span>
      </div>
      <div className="stats-chart-container">
        <div className="bars progress-bars" role="img" aria-label={summary} style={columns}>
          {days.map((d) => {
            const v = valueOf(d);
            const total = v.done + v.failed;
            return (
              <div className="bar" key={d.start}>
                {days.length <= 7 && total > 0 ? (
                  <span className="bar-total">{formatAmount(total, unit)}</span>
                ) : null}
                <div className="bar-stack">
                  <div className="bar-forgot" style={{ height: (v.failed / max) * BAR_AREA_PX }} />
                  <div className="bar-done" style={{ height: (v.done / max) * BAR_AREA_PX }} />
                </div>
              </div>
            );
          })}
        </div>
        <div className="bar-labels" aria-hidden="true" style={columns}>
          {days.map((d, i) => (
            <span key={d.start}>{i % labelEvery === 0 ? dayLabel(d.start, days.length) : ""}</span>
          ))}
        </div>
      </div>
    </section>
  );
}

export function VelocityCard({
  weeks,
  velocity,
  capacity,
}: {
  weeks: WeekBucket[];
  velocity: number | null;
  capacity: number | null;
}) {
  const max = Math.max(1, capacity ?? 0, velocity ?? 0, ...weeks.map((w) => w.done_hours)) * 1.1;
  const lineBottom = (value: number) => (value / max) * BAR_AREA_PX;
  const columns = { gridTemplateColumns: `repeat(${weeks.length}, minmax(0, 1fr))` };
  const summary = weeks
    .map((w) => `Week of ${new Date(w.start).toLocaleDateString()}: ${formatHours(w.done_hours)}`)
    .join("; ");
  const isCapacityHigh = velocity !== null && capacity !== null && velocity < capacity * 0.9;

  return (
    <section className="card progress-card-wide" aria-labelledby="velocity-heading">
      <div className="chart-card-head">
        <h2 id="velocity-heading">Velocity · last {weeks.length} weeks</h2>
        {capacity !== null ? (
          <span className="legend-item">
            <span className="legend-line is-capacity" aria-hidden="true" />
            Capacity {formatHours(capacity)}
          </span>
        ) : null}
        {velocity !== null ? (
          <span className="legend-item">
            <span className="legend-line is-velocity" aria-hidden="true" />
            Median {formatHours(velocity)}
          </span>
        ) : null}
      </div>
      <div className="stats-chart-container">
        <div
          className="velocity-chart"
          role="img"
          aria-label={`Estimated hours done per week. ${summary}`}
        >
          {capacity !== null ? (
            <div className="velocity-line is-capacity" style={{ bottom: lineBottom(capacity) }} />
          ) : null}
          {velocity !== null ? (
            <div className="velocity-line is-velocity" style={{ bottom: lineBottom(velocity) }} />
          ) : null}
          <div className="bars progress-bars" style={columns}>
            {weeks.map((w) => (
              <div className="bar" key={w.start}>
                <span className="bar-total">
                  {w.done_hours > 0 ? formatHours(w.done_hours) : ""}
                </span>
                <div className="bar-stack">
                  <div
                    className={w.is_complete ? "bar-week" : "bar-week is-running"}
                    style={{ height: (w.done_hours / max) * BAR_AREA_PX }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="bar-labels" aria-hidden="true" style={columns}>
          {weeks.map((w) => (
            <span key={w.start}>
              {new Date(w.start).toLocaleDateString(undefined, { month: "short", day: "numeric" })}
            </span>
          ))}
        </div>
      </div>
      {velocity === null ? (
        <p className="progress-note">
          Your velocity shows once three weeks have estimated tickets done.
        </p>
      ) : isCapacityHigh ? (
        <p className="progress-note">
          You usually finish about {formatHours(velocity)} a week, below your{" "}
          {formatHours(capacity ?? 0)} capacity.{" "}
          <Link to="/settings#capacity">Adjust capacity</Link>
        </p>
      ) : null}
    </section>
  );
}

function PriorityRow({ row, unit }: { row: PriorityBreakdown; unit: ProgressUnit }) {
  const planned = unit === "hours" ? row.planned_hours : row.planned_count;
  const done = unit === "hours" ? row.done_hours : row.done_count;
  const percent = getPercent(done, planned);
  return (
    <div className="priority-row">
      <div className="priority-row-head">
        <PriorityBadge priority={row.priority} />
        <span className="priority-row-text">
          {formatAmount(done, unit)} of {formatAmount(planned, unit)} done
        </span>
        <span className="muted">{formatPercent(percent)}</span>
      </div>
      <div className="progress" aria-hidden="true">
        <div className="progress-fill is-done" style={{ width: `${percent ?? 0}%` }} />
      </div>
    </div>
  );
}

export function PriorityCard({ rows, unit }: { rows: PriorityBreakdown[]; unit: ProgressUnit }) {
  return (
    <section className="card" aria-labelledby="priority-heading">
      <h2 id="priority-heading">By priority</h2>
      <div className="priority-rows">
        {rows.map((r) => (
          <PriorityRow key={r.priority} row={r} unit={unit} />
        ))}
      </div>
    </section>
  );
}

function describeAttention(item: AttentionItem, now: Date): string {
  const days = Math.max(
    1,
    Math.floor((now.getTime() - new Date(item.since).getTime()) / 86_400_000),
  );
  return item.reason === "overdue" ? `Overdue ${days} d` : `In Doing ${days} d`;
}

export function AttentionCard({
  items,
  unestimatedCount,
  now,
}: {
  items: AttentionItem[];
  unestimatedCount: number;
  now: Date;
}) {
  return (
    <section className="card" aria-labelledby="attention-heading">
      <h2 id="attention-heading">Needs attention</h2>
      {items.length === 0 && unestimatedCount === 0 ? (
        <p className="muted progress-empty">Nothing overdue or stuck. Nice.</p>
      ) : (
        <ul className="attention-list">
          {items.map((item) => (
            <li key={item.ticket_id}>
              <Link to={`/tickets/${item.ticket_id}`}>
                <span className="estimate-badge">
                  {item.estimate_minutes !== null ? formatEstimate(item.estimate_minutes) : "?"}
                </span>
                <span className="attention-title">{item.title}</span>
                <span className={`attention-reason is-${item.reason}`}>
                  {describeAttention(item, now)}
                </span>
              </Link>
            </li>
          ))}
          {unestimatedCount > 0 ? (
            <li className="attention-unestimated">
              <span className="estimate-badge is-empty">?</span>
              <span className="attention-title">
                {unestimatedCount} planned {unestimatedCount === 1 ? "ticket has" : "tickets have"}{" "}
                no estimate
              </span>
            </li>
          ) : null}
        </ul>
      )}
      <p className="progress-note">“In Doing” flags tickets past twice your median cycle time.</p>
    </section>
  );
}

export function GoalsCard({ goals, unit }: { goals: GoalProgress[]; unit: ProgressUnit }) {
  return (
    <section className="card" aria-labelledby="goals-heading">
      <h2 id="goals-heading">Goals</h2>
      {goals.length === 0 ? (
        <p className="muted progress-empty">
          Tickets with subtasks scheduled in this period show their progress here.
        </p>
      ) : (
        <div className="priority-rows">
          {goals.map((g) => {
            const useHours = unit === "hours" && g.children_hours > 0;
            const done = useHours ? g.children_done_hours : g.children_done_count;
            const total = useHours ? g.children_hours : g.children_count;
            const percent = getPercent(done, total) ?? 0;
            return (
              <div className="priority-row" key={g.ticket_id}>
                <div className="priority-row-head">
                  <Link to={`/tickets/${g.ticket_id}`} className="priority-row-text">
                    {g.title}
                  </Link>
                  <span className="muted">
                    {formatAmount(done, useHours ? "hours" : "tickets")} /{" "}
                    {formatAmount(total, useHours ? "hours" : "tickets")}
                    {g.done_in_period_count > 0 ? ` · +${g.done_in_period_count} this period` : ""}
                  </span>
                </div>
                <div className="progress" aria-hidden="true">
                  <div
                    className={percent === 100 ? "progress-fill is-done" : "progress-fill"}
                    style={{ width: `${percent}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
