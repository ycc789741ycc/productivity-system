import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "../Icon";
import { PriorityBadge, formatEstimate, formatHours } from "../tickets";
import { SprintPlanPanel } from "./SprintPlanPanel";
import { useBacklog, useReorderBacklog, useSprintMembership, useSprintOverview } from "./queries";
import type { BacklogTicket } from "./types";

type BacklogFilter = "all" | "high" | "due" | "unestimated";

const FILTERS: { value: BacklogFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "high", label: "High" },
  { value: "due", label: "Has due date" },
  { value: "unestimated", label: "Needs estimate" },
];

function isShown(ticket: BacklogTicket, filter: BacklogFilter): boolean {
  if (filter === "high") return ticket.priority === "High";
  if (filter === "due") return ticket.due_at !== null;
  if (filter === "unestimated") return ticket.estimate_minutes === null;
  return true;
}

function formatDue(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/** The ids with `id` moved `by` places (negative = up), or to the top with "top". */
function getMovedOrder(ids: string[], id: string, by: number | "top"): string[] {
  const from = ids.indexOf(id);
  if (from < 0) return ids;
  const to = by === "top" ? 0 : Math.max(0, Math.min(ids.length - 1, from + by));
  const next = ids.filter((x) => x !== id);
  next.splice(to, 0, id);
  return next;
}

interface Props {
  /** Injected in tests; defaults to the current time. */
  now?: Date;
}

export function BacklogPage({ now: nowProp }: Props) {
  const [now] = useState(() => nowProp ?? new Date());
  const backlog = useBacklog();
  const overview = useSprintOverview();
  const membership = useSprintMembership();
  const reorder = useReorderBacklog();
  const [filter, setFilter] = useState<BacklogFilter>("all");

  const items = useMemo(() => backlog.data?.items ?? [], [backlog.data]);
  const ids = useMemo(() => items.map((t) => t.id), [items]);
  const shown = items.filter((t) => isShown(t, filter));
  const active = overview.data?.active ?? null;
  const planned = overview.data?.planned ?? null;
  // Both open sprints take tickets; with both, the buttons say which is which.
  const pullTargets = [
    ...(active ? [{ sprint: active, text: planned ? "Now →" : "Pull →" }] : []),
    ...(planned ? [{ sprint: planned, text: active ? "Next →" : "Pull →" }] : []),
  ];
  const error = membership.error ?? reorder.error;

  function move(id: string, by: number | "top") {
    const next = getMovedOrder(ids, id, by);
    if (next.join() !== ids.join()) reorder.mutate(next);
  }

  return (
    <div className="page backlog-page">
      <header className="page-header">
        <div className="page-title">
          <h1>Backlog</h1>
          <span className="page-subtitle">
            {backlog.data
              ? `${items.length} tickets waiting · ${formatHours(backlog.data.total_hours)} estimated · ranked top to bottom`
              : "Ranked top to bottom"}
          </span>
        </div>
        <div className="page-header-actions">
          <Link to="/backlog/proposal" className="button secondary">
            <Icon name="sparkle" />
            ChatGPT proposal
          </Link>
          <Link to="/tickets" className="button">
            <Icon name="plus" />
            New ticket
          </Link>
        </div>
      </header>

      {error ? (
        <p className="error" role="alert">
          {error.detail ?? error.message}
        </p>
      ) : null}

      <div className="backlog-layout">
        <section className="card backlog-list" aria-labelledby="backlog-heading">
          <div className="backlog-toolbar">
            <h2 id="backlog-heading" className="visually-hidden">
              Ranked backlog
            </h2>
            <div className="pill-group" role="group" aria-label="Filter">
              {FILTERS.map((f) => (
                <button
                  key={f.value}
                  type="button"
                  className="pill"
                  aria-pressed={filter === f.value}
                  onClick={() => setFilter(f.value)}
                >
                  {f.label}
                </button>
              ))}
            </div>
            {backlog.data && backlog.data.unestimated_count > 0 ? (
              <span className="muted backlog-hint">
                {backlog.data.unestimated_count} without an estimate
              </span>
            ) : null}
          </div>

          {backlog.isPending ? (
            <p className="loading">Loading backlog…</p>
          ) : backlog.error ? (
            <p className="error" role="alert">
              {backlog.error.detail ?? "Could not load the backlog."}
            </p>
          ) : shown.length === 0 ? (
            <p className="muted backlog-empty">
              {items.length === 0
                ? "Nothing waiting. New tickets land at the bottom of the backlog."
                : "No tickets match this filter."}
            </p>
          ) : (
            <ol className="backlog-rows">
              {shown.map((t) => {
                const position = ids.indexOf(t.id);
                return (
                  <li key={t.id} className="backlog-row">
                    <span className="backlog-rank" aria-label={`Rank ${position + 1}`}>
                      {position + 1}
                    </span>
                    <div className="backlog-main">
                      <Link to={`/tickets/${t.id}`} className="backlog-title">
                        {t.title}
                      </Link>
                      <div className="backlog-meta">
                        <PriorityBadge priority={t.priority} />
                        {t.status === "Doing" ? <span className="muted">Doing</span> : null}
                        {t.due_at ? (
                          <span className="backlog-due">Due {formatDue(t.due_at)}</span>
                        ) : null}
                        {t.parent_title ? <span className="muted">↳ {t.parent_title}</span> : null}
                      </div>
                    </div>
                    <span
                      className={
                        t.estimate_minutes === null ? "estimate-badge is-empty" : "estimate-badge"
                      }
                    >
                      {t.estimate_minutes === null ? "?" : formatEstimate(t.estimate_minutes)}
                    </span>
                    <div className="backlog-actions">
                      <button
                        type="button"
                        className="ghost icon-button"
                        aria-label={`Move ${t.title} to the top`}
                        title="Move to top"
                        disabled={position === 0 || reorder.isPending}
                        onClick={() => move(t.id, "top")}
                      >
                        <Icon name="chevronsUp" />
                      </button>
                      <button
                        type="button"
                        className="ghost icon-button"
                        aria-label={`Move ${t.title} up`}
                        title="Move up"
                        disabled={position === 0 || reorder.isPending}
                        onClick={() => move(t.id, -1)}
                      >
                        <Icon name="chevronUp" />
                      </button>
                      <button
                        type="button"
                        className="ghost icon-button"
                        aria-label={`Move ${t.title} down`}
                        title="Move down"
                        disabled={position === ids.length - 1 || reorder.isPending}
                        onClick={() => move(t.id, 1)}
                      >
                        <Icon name="chevronDown" />
                      </button>
                      {pullTargets.map(({ sprint, text }) => (
                        <button
                          key={sprint.id}
                          type="button"
                          className="secondary backlog-pull"
                          aria-label={`Pull ${t.title} into Sprint ${sprint.number}`}
                          title={`Sprint ${sprint.number} (${sprint.status})`}
                          disabled={membership.isPending}
                          onClick={() =>
                            membership.mutate({
                              sprintId: sprint.id,
                              ticketId: t.id,
                              isInSprint: true,
                            })
                          }
                        >
                          {text}
                        </button>
                      ))}
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </section>

        <SprintPlanPanel overview={overview} now={now} />
      </div>
    </div>
  );
}
