import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Icon } from "../Icon";
import { PriorityBadge, formatEstimate, formatHours } from "../tickets";
import {
  useApplyProposal,
  useDismissProposal,
  usePendingProposal,
  useSprintOverview,
} from "./queries";
import type { Forecast, Proposal, ProposalEntry, Sprint } from "./types";

/** The estimate an entry adds when accepted into the sprint, in hours. */
function getEntryHours(entry: ProposalEntry): number {
  const minutes = entry.new_ticket?.estimate_minutes ?? entry.ticket?.estimate_minutes ?? 0;
  return minutes / 60;
}

export function ProposalPage() {
  const overview = useSprintOverview();
  // A proposal targets the planned sprint, or the active one when none is planned.
  const sprint = overview.data?.planned ?? overview.data?.active ?? null;
  const proposal = usePendingProposal(sprint?.id);

  return (
    <div className="page proposal-page">
      <header className="page-header">
        <div className="page-title">
          <Link to="/backlog" className="back-link">
            ‹ Backlog
          </Link>
          <h1>{sprint ? `ChatGPT's plan for Sprint ${sprint.number}` : "ChatGPT's plan"}</h1>
          <span className="page-subtitle">Nothing changes until you apply it.</span>
        </div>
      </header>
      {overview.isPending || (sprint && proposal.isPending) ? (
        <p className="loading">Loading proposal…</p>
      ) : overview.error || proposal.error ? (
        <p className="error" role="alert">
          {(overview.error ?? proposal.error)?.detail ?? "Could not load the proposal."}
        </p>
      ) : !sprint || !proposal.data ? (
        <div className="card empty-state">
          <Icon name="sparkle" size={24} />
          <h2>No proposal waiting</h2>
          <p className="muted" style={{ margin: 0 }}>
            {sprint
              ? `Ask ChatGPT to plan Sprint ${sprint.number}, for example "Plan my next sprint and check my calendar". Its proposal shows up here for you to review.`
              : "Plan a sprint from the backlog first, then ask ChatGPT to plan it."}
          </p>
        </div>
      ) : (
        <ProposalReview
          key={proposal.data.id}
          proposal={proposal.data}
          sprint={sprint}
          forecast={overview.data.forecast}
        />
      )}
    </div>
  );
}

interface ReviewProps {
  proposal: Proposal;
  sprint: Sprint;
  forecast: Forecast;
}

function ProposalReview({ proposal, sprint, forecast }: ReviewProps) {
  const navigate = useNavigate();
  const apply = useApplyProposal();
  const dismiss = useDismissProposal();
  const [isAdjustmentAccepted, setAdjustmentAccepted] = useState(
    proposal.capacity_adjustment_hours !== null,
  );
  const [rejected, setRejected] = useState<ReadonlySet<number>>(() => new Set());

  const accepted = proposal.entries
    .map((entry, index) => ({ entry, index }))
    .filter(({ entry, index }) => !rejected.has(index) && !entry.is_missing);
  const sprintHours = accepted
    .filter(({ entry }) => entry.is_in_sprint)
    .reduce((sum, { entry }) => sum + getEntryHours(entry), 0);
  // The forecast shown is for the planned sprint; swap in this proposal's adjustment.
  const baseHours = forecast.velocity_hours !== null ? forecast.velocity_hours : null;
  const adjusted =
    baseHours === null
      ? null
      : Math.max(
          0,
          baseHours + (isAdjustmentAccepted ? (proposal.capacity_adjustment_hours ?? 0) : 0),
        );
  const changeCount = accepted.length + (isAdjustmentAccepted ? 1 : 0);
  const lastInSprint = proposal.entries.reduce(
    (last, entry, index) => (entry.is_in_sprint ? index : last),
    -1,
  );
  const error = apply.error ?? dismiss.error;

  function toggle(index: number) {
    setRejected((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  }

  return (
    <>
      {proposal.summary ? <p className="card proposal-summary">{proposal.summary}</p> : null}

      {proposal.capacity_adjustment_hours !== null ? (
        <section
          className={
            isAdjustmentAccepted ? "card proposal-adjustment is-on" : "card proposal-adjustment"
          }
          aria-labelledby="adjustment-heading"
        >
          <input
            id="accept-adjustment"
            type="checkbox"
            checked={isAdjustmentAccepted}
            onChange={(e) => setAdjustmentAccepted(e.target.checked)}
          />
          <label htmlFor="accept-adjustment" className="proposal-adjustment-text">
            <span id="adjustment-heading" className="proposal-adjustment-title">
              Capacity adjustment · Sprint {sprint.number} only
            </span>
            <span className="muted">
              {proposal.capacity_adjustment_hours > 0 ? "+" : ""}
              {formatHours(proposal.capacity_adjustment_hours)}
              {proposal.capacity_adjustment_note ? ` · ${proposal.capacity_adjustment_note}` : ""}
            </span>
          </label>
          {baseHours !== null && adjusted !== null ? (
            <span className="proposal-adjustment-value">
              <s>{formatHours(baseHours)}</s> <strong>{formatHours(adjusted)}</strong>
            </span>
          ) : null}
        </section>
      ) : null}

      <section className="card proposal-entries" aria-label="Proposed order">
        <ol>
          {proposal.entries.map((entry, index) => {
            const isOn = !rejected.has(index) && !entry.is_missing;
            const title = entry.new_ticket?.title ?? entry.ticket?.title ?? "A deleted ticket";
            const minutes = entry.new_ticket?.estimate_minutes ?? entry.ticket?.estimate_minutes;
            const priority = entry.new_ticket?.priority ?? entry.ticket?.priority;
            const isAlreadyIn = entry.ticket?.sprint_id === sprint.id;
            const placement = entry.new_ticket
              ? "New ticket"
              : entry.is_in_sprint
                ? isAlreadyIn
                  ? "Stays in sprint"
                  : "Into sprint"
                : isAlreadyIn
                  ? "Out of sprint"
                  : "Backlog";
            return (
              <li key={index}>
                <div className={isOn ? "proposal-row" : "proposal-row is-off"}>
                  <input
                    type="checkbox"
                    checked={isOn}
                    disabled={entry.is_missing}
                    onChange={() => toggle(index)}
                    aria-label={`Accept: ${title}`}
                  />
                  <span className="proposal-rank">{index + 1}</span>
                  <div className="proposal-main">
                    <span className="proposal-title">{title}</span>
                    <span className="proposal-meta">
                      <span
                        className={entry.is_in_sprint ? "proposal-place is-in" : "proposal-place"}
                      >
                        {placement}
                      </span>
                      {priority ? <PriorityBadge priority={priority} /> : null}
                      {entry.reasons.map((r) => (
                        <span className="proposal-reason" key={r}>
                          {r}
                        </span>
                      ))}
                      {entry.is_missing ? (
                        <span className="muted">Deleted or resolved since</span>
                      ) : null}
                    </span>
                  </div>
                  <span className={minutes == null ? "estimate-badge is-empty" : "estimate-badge"}>
                    {minutes == null ? "?" : formatEstimate(minutes)}
                  </span>
                </div>
                {index === lastInSprint ? (
                  <div className="proposal-cut">
                    Sprint {sprint.number} line · {formatHours(sprintHours)}
                    {adjusted !== null ? ` of ${formatHours(adjusted)}` : ""}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ol>
      </section>

      {error ? (
        <p className="error" role="alert">
          {error.detail ?? error.message}
        </p>
      ) : null}
      {apply.data && apply.data.skipped_entries.length > 0 ? (
        <p className="progress-note" role="status">
          {apply.data.skipped_entries.length} accepted line(s) were skipped: their ticket was
          resolved or deleted in the meantime.
        </p>
      ) : null}

      <div className="proposal-actions">
        <button
          type="button"
          className="secondary"
          disabled={dismiss.isPending || apply.isPending}
          onClick={() =>
            dismiss.mutate(proposal.id, { onSuccess: () => void navigate("/backlog") })
          }
        >
          Dismiss
        </button>
        <button
          type="button"
          disabled={changeCount === 0 || apply.isPending || dismiss.isPending}
          onClick={() =>
            apply.mutate(
              {
                id: proposal.id,
                input: {
                  is_adjustment_accepted: isAdjustmentAccepted,
                  accepted_entries: accepted.map(({ index }) => index),
                },
              },
              {
                onSuccess: (result) => {
                  if (result.skipped_entries.length === 0) void navigate("/backlog");
                },
              },
            )
          }
        >
          {apply.isPending
            ? "Applying…"
            : `Apply ${changeCount} ${changeCount === 1 ? "change" : "changes"}`}
        </button>
      </div>
      <p className="muted proposal-foot">
        Received{" "}
        {new Date(proposal.created_at).toLocaleString(undefined, {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        })}
        . ChatGPT may have looked at your calendar or email to write this; the app stores only the
        proposal itself.
      </p>
    </>
  );
}
