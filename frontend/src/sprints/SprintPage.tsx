import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Icon } from "../Icon";
import { PriorityBadge, formatEstimate, formatHours } from "../tickets";
import type { TicketStatus } from "../tickets";
import { formatSprintRange, getBurndown, getDaysLeft } from "./planning";
import { useCloseSprint, useSprintOverview, useSprintTickets } from "./queries";
import type { BacklogTicket, Sprint } from "./types";

const COLUMNS: { name: string; statuses: TicketStatus[]; dot: string }[] = [
  { name: "Open", statuses: ["Open"], dot: "is-open" },
  { name: "Doing", statuses: ["Doing"], dot: "is-doing" },
  { name: "Resolved", statuses: ["Done", "Failed"], dot: "is-done" },
];

interface Props {
  /** Injected in tests; defaults to the current time. */
  now?: Date;
}

export function SprintPage({ now: nowProp }: Props) {
  const [now] = useState(() => nowProp ?? new Date());
  const overview = useSprintOverview();

  if (overview.isPending) return <p className="loading">Loading sprint…</p>;
  if (overview.error) {
    return (
      <p className="error" role="alert">
        {overview.error.detail ?? "Could not load the sprint."}
      </p>
    );
  }
  const active = overview.data.active;
  if (!active) {
    const planned = overview.data.planned;
    return (
      <div className="page">
        <header className="page-header">
          <div className="page-title">
            <h1>Sprint</h1>
          </div>
        </header>
        <div className="card empty-state">
          <Icon name="sprint" size={24} />
          <h2>No sprint running</h2>
          <p className="muted" style={{ margin: 0 }}>
            {planned
              ? `Sprint ${planned.number} is planned for ${formatSprintRange(planned)}. Start it from the backlog.`
              : "Plan a sprint from the backlog, pull tickets into it, then start it."}
          </p>
          <Link to="/backlog" className="button">
            Go to the backlog
          </Link>
        </div>
      </div>
    );
  }
  return <ActiveSprint sprint={active} now={now} />;
}

function ActiveSprint({ sprint, now }: { sprint: Sprint; now: Date }) {
  const tickets = useSprintTickets(sprint.id);
  const close = useCloseSprint();
  const navigate = useNavigate();
  const items = tickets.data ?? [];
  const openItems = items.filter((t) => t.status === "Open" || t.status === "Doing");
  const unfinishedHours = openItems.reduce((s, t) => s + (t.estimate_minutes ?? 0), 0) / 60;
  const daysLeft = getDaysLeft(sprint, now);
  const hasEnded = new Date(sprint.end_at) <= now;
  const committed = sprint.committed_hours ?? 0;
  const added = Math.max(0, sprint.scope_hours - committed);
  const followThrough =
    sprint.scope_hours > 0 ? Math.round((sprint.done_now_hours / sprint.scope_hours) * 100) : null;

  return (
    <div className="page sprint-page">
      <header className="page-header">
        <div className="page-title">
          <div className="sprint-title-row">
            <h1>Sprint {sprint.number}</h1>
            <span
              className={
                hasEnded || daysLeft <= 1 ? "sprint-chip is-warning" : "sprint-chip is-active"
              }
            >
              {hasEnded ? "Ended" : daysLeft <= 1 ? "Last day" : `${daysLeft} days left`}
            </span>
          </div>
          <span className="page-subtitle">
            {formatSprintRange(sprint)}
            {sprint.goal ? (
              <>
                {" · Goal: "}
                <span className="sprint-goal">{sprint.goal}</span>
              </>
            ) : null}
          </span>
        </div>
        <div className="page-header-actions">
          <Link to="/progress?period=sprint" className="button secondary">
            See in Progress
          </Link>
        </div>
      </header>

      <section className="card sprint-close" aria-labelledby="close-heading">
        <div className="sprint-close-text">
          <h2 id="close-heading">
            {hasEnded ? `Sprint ${sprint.number} has ended` : `Close Sprint ${sprint.number}`}
          </h2>
          <span>
            {openItems.length === 0
              ? `Everything is resolved. ${formatHours(sprint.done_now_hours)} Done goes into your velocity history.`
              : `${openItems.length} unfinished ${openItems.length === 1 ? "ticket" : "tickets"} (${formatHours(unfinishedHours)}) move straight into the next sprint. ${formatHours(sprint.done_now_hours)} Done goes into your velocity history.`}
          </span>
        </div>
        <button
          type="button"
          className="dark"
          disabled={close.isPending}
          onClick={() => close.mutate(sprint.id, { onSuccess: () => void navigate("/backlog") })}
        >
          {close.isPending ? "Closing…" : "Close and plan the next sprint"}
        </button>
        {close.error ? (
          <p className="error" role="alert">
            {close.error.detail ?? close.error.message}
          </p>
        ) : null}
      </section>

      <dl className="kpi-grid">
        <div className="kpi">
          <dt>Committed</dt>
          <dd>
            <span className="kpi-value">{formatHours(committed)}</span>
            <span className="kpi-sub">
              {added > 0 ? `+ ${formatHours(added)} added since the start` : "at the start"}
              {sprint.forecast_hours !== null
                ? ` · forecast ${formatHours(sprint.forecast_hours)}`
                : ""}
            </span>
          </dd>
        </div>
        <div className="kpi">
          <dt>Done</dt>
          <dd>
            <span className="kpi-value">{formatHours(sprint.done_now_hours)}</span>
            <span className="kpi-sub">
              {items.filter((t) => t.status === "Done").length} of {sprint.ticket_count} tickets
            </span>
          </dd>
        </div>
        <div className="kpi">
          <dt>Follow-through</dt>
          <dd>
            <span className="kpi-value">{followThrough === null ? "—" : `${followThrough}%`}</span>
            <span className="kpi-sub">Done ÷ scope, in estimated hours</span>
          </dd>
        </div>
        <div className={unfinishedHours > 0 && daysLeft <= 1 ? "kpi is-warning" : "kpi"}>
          <dt>Still open</dt>
          <dd>
            <span className="kpi-value">{formatHours(unfinishedHours)}</span>
            <span className="kpi-sub">
              {sprint.unestimated_count > 0
                ? `${sprint.unestimated_count} without an estimate`
                : "moves to the next sprint on close"}
            </span>
          </dd>
        </div>
      </dl>

      <Burndown sprint={sprint} tickets={items} now={now} />

      {tickets.isPending ? (
        <p className="loading">Loading tickets…</p>
      ) : (
        <section className="sprint-columns" aria-label="Sprint tickets">
          {COLUMNS.map((col) => {
            const colItems = items.filter((t) => col.statuses.includes(t.status));
            const hours = colItems.reduce((s, t) => s + (t.estimate_minutes ?? 0), 0) / 60;
            return (
              <div className="sprint-column" key={col.name}>
                <div className="sprint-column-head">
                  <span className={`status-dot ${col.dot}`} aria-hidden="true" />
                  <h2>{col.name}</h2>
                  <span className="muted">
                    {colItems.length} · {formatHours(hours)}
                  </span>
                </div>
                {colItems.map((t) => (
                  <SprintCard key={t.id} ticket={t} />
                ))}
              </div>
            );
          })}
        </section>
      )}
    </div>
  );
}

function SprintCard({ ticket }: { ticket: BacklogTicket }) {
  return (
    <Link to={`/tickets/${ticket.id}`} className="sprint-card">
      <span className="sprint-card-title">{ticket.title}</span>
      <span className="sprint-card-meta">
        <PriorityBadge priority={ticket.priority} />
        <span
          className={
            ticket.estimate_minutes === null ? "estimate-badge is-empty" : "estimate-badge"
          }
        >
          {ticket.estimate_minutes === null ? "?" : formatEstimate(ticket.estimate_minutes)}
        </span>
        {ticket.status === "Failed" ? <span className="muted">Failed</span> : null}
        {ticket.is_carried_over ? <span className="muted">Carried over</span> : null}
      </span>
    </Link>
  );
}

const CHART = { width: 640, height: 220, left: 40, right: 20, top: 16, bottom: 28 };

function Burndown({
  sprint,
  tickets,
  now,
}: {
  sprint: Sprint;
  tickets: BacklogTicket[];
  now: Date;
}) {
  const points = getBurndown(tickets, sprint, now);
  const start = new Date(sprint.start_at).getTime();
  const end = new Date(sprint.end_at).getTime();
  const scope = points[0]?.remainingHours ?? 0;
  const max = Math.max(1, scope);
  const plotW = CHART.width - CHART.left - CHART.right;
  const plotH = CHART.height - CHART.top - CHART.bottom;
  const x = (t: number) => CHART.left + ((t - start) / (end - start)) * plotW;
  const y = (h: number) => CHART.top + (1 - h / max) * plotH;
  const actual = points.map(
    (p) => `${x(p.day.getTime()).toFixed(1)},${y(p.remainingHours).toFixed(1)}`,
  );
  const last = points.at(-1);
  const summary = `${formatHours(scope)} in scope, ${formatHours(last?.remainingHours ?? scope)} left now`;

  return (
    <section className="card" aria-labelledby="burndown-heading">
      <div className="chart-card-head">
        <h2 id="burndown-heading">Burndown · estimated hours left</h2>
        <span className="legend-item">
          <span className="legend-line is-ideal" aria-hidden="true" />
          Ideal
        </span>
        <span className="legend-item">
          <span className="legend-line is-actual" aria-hidden="true" />
          Actual
        </span>
      </div>
      <svg
        className="burndown"
        viewBox={`0 0 ${CHART.width} ${CHART.height}`}
        role="img"
        aria-label={`Burndown: ${summary}`}
      >
        <line
          className="burndown-axis"
          x1={CHART.left}
          x2={CHART.width - CHART.right}
          y1={y(0)}
          y2={y(0)}
        />
        <text className="burndown-label" x={CHART.left - 8} y={y(max) + 4} textAnchor="end">
          {formatHours(max)}
        </text>
        <text className="burndown-label" x={CHART.left - 8} y={y(0) + 4} textAnchor="end">
          0
        </text>
        <text className="burndown-label" x={CHART.left} y={CHART.height - 6} textAnchor="start">
          {new Date(start).toLocaleDateString(undefined, { month: "short", day: "numeric" })}
        </text>
        <text
          className="burndown-label"
          x={CHART.width - CHART.right}
          y={CHART.height - 6}
          textAnchor="end"
        >
          {new Date(end - 1).toLocaleDateString(undefined, { month: "short", day: "numeric" })}
        </text>
        <line className="burndown-ideal" x1={x(start)} y1={y(scope)} x2={x(end)} y2={y(0)} />
        <polyline className="burndown-actual" points={actual.join(" ")} />
        {last ? (
          <circle
            className="burndown-dot"
            cx={x(last.day.getTime())}
            cy={y(last.remainingHours)}
            r={4}
          />
        ) : null}
      </svg>
    </section>
  );
}
