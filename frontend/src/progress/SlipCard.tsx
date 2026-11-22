import { Link } from "react-router-dom";

import { formatEstimate, formatShortDate } from "../tickets";
import { describeSlipChange, formatAmount, formatSlipDays, getBarWidth } from "./metrics";
import type { ProgressUnit, SlipBucketKey, SlipSummary, SlipWeek } from "./types";

const TREND_AREA_PX = 96;

const BUCKET_LABELS: Record<SlipBucketKey, string> = {
  on_time: "On time",
  under_1_day: "< 1 day",
  "1_to_3_days": "1–3 days",
  "3_to_7_days": "3–7 days",
  over_7_days: "> 7 days",
};

function SlipTrend({ weeks }: { weeks: SlipWeek[] }) {
  const max = Math.max(1, ...weeks.map((w) => w.median_slip_days ?? 0)) * 1.1;
  const columns = { gridTemplateColumns: `repeat(${weeks.length}, minmax(0, 1fr))` };
  const summary = weeks
    .map(
      (w) =>
        `Week of ${new Date(w.start).toLocaleDateString()}: ${
          w.median_slip_days === null
            ? "nothing late"
            : `median ${formatSlipDays(w.median_slip_days)}, ${w.late_count} of ${w.finished_count} late`
        }`,
    )
    .join("; ");
  return (
    <div className="slip-trend">
      <h3 className="slip-subheading">Median slip · last {weeks.length} weeks</h3>
      <div className="stats-chart-container">
        <div
          className="bars slip-trend-bars"
          role="img"
          aria-label={`Median days late per week. ${summary}`}
          style={columns}
        >
          {weeks.map((w) => (
            <div className="bar" key={w.start}>
              <span className="bar-total">
                {w.median_slip_days !== null ? formatSlipDays(w.median_slip_days) : ""}
              </span>
              <div className="bar-stack">
                <div
                  className={w.is_complete ? "bar-slip" : "bar-slip is-running"}
                  style={{ height: ((w.median_slip_days ?? 0) / max) * TREND_AREA_PX }}
                />
              </div>
            </div>
          ))}
        </div>
        <div className="bar-labels" aria-hidden="true" style={columns}>
          {weeks.map((w) => (
            <span key={w.start}>
              {new Date(w.start).toLocaleDateString(undefined, { month: "short", day: "numeric" })}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

export function SlipCard({ slip, unit }: { slip: SlipSummary; unit: ProgressUnit }) {
  const useHours = unit === "hours";
  const late = useHours ? slip.late_hours : slip.late_count;
  const finished = useHours ? slip.finished_hours : slip.finished_count;
  const bucketValue = (b: SlipSummary["buckets"][number]) => (useHours ? b.hours : b.count);
  const bucketScale = Math.max(1, ...slip.buckets.map(bucketValue));

  return (
    <section className="card progress-card-wide" aria-labelledby="slip-heading">
      <div className="chart-card-head">
        <h2 id="slip-heading">Due-date slip</h2>
        <span className={slip.late_count > 0 ? "plan-note is-warning" : "plan-note"}>
          {finished === 0
            ? "nothing with a due date finished"
            : `${formatAmount(late, unit)} of ${formatAmount(finished, unit)} late`}
        </span>
      </div>

      {slip.finished_count === 0 && slip.open_late_count === 0 ? (
        <p className="muted progress-empty">
          Tickets with a due date that are Done in this period show how late they finished here.
        </p>
      ) : (
        <>
          <dl className="slip-figures">
            <div>
              <dt>Median slip</dt>
              <dd>
                <span className="slip-figure-value">{formatSlipDays(slip.median_slip_days)}</span>
                <span className="kpi-sub">
                  {describeSlipChange(slip.median_slip_days, slip.previous_median_slip_days)}
                </span>
              </dd>
            </div>
            <div>
              <dt>Average slip</dt>
              <dd>
                <span className="slip-figure-value">{formatSlipDays(slip.average_slip_days)}</span>
                <span className="kpi-sub">over late finishes</span>
              </dd>
            </div>
            <div>
              <dt>Worst</dt>
              <dd>
                <span className="slip-figure-value">{formatSlipDays(slip.max_slip_days)}</span>
                <span className="kpi-sub">this period</span>
              </dd>
            </div>
            <div className={slip.open_late_count > 0 ? "is-warning" : undefined}>
              <dt>Late, still open</dt>
              <dd>
                <span className="slip-figure-value">{slip.open_late_count}</span>
                <span className="kpi-sub">
                  {slip.open_max_slip_days !== null
                    ? `oldest ${formatSlipDays(slip.open_max_slip_days)}`
                    : "nothing past due"}
                </span>
              </dd>
            </div>
          </dl>

          <div className="slip-columns">
            <div>
              <h3 className="slip-subheading">How late tickets finished</h3>
              <div className="slip-buckets">
                {slip.buckets.map((b) => (
                  <div className="slip-bucket" key={b.key}>
                    <span className="slip-bucket-label">{BUCKET_LABELS[b.key]}</span>
                    <div className="progress" aria-hidden="true">
                      <div
                        className={
                          b.key === "on_time" ? "progress-fill is-done" : "progress-fill is-late"
                        }
                        style={{ width: getBarWidth(bucketValue(b), bucketScale) }}
                      />
                    </div>
                    <span className="slip-bucket-value">{formatAmount(bucketValue(b), unit)}</span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h3 className="slip-subheading">Latest late finishes</h3>
              {slip.tickets.length === 0 ? (
                <p className="muted progress-empty">Everything finished on time.</p>
              ) : (
                <ul className="attention-list">
                  {slip.tickets.map((t) => (
                    <li key={t.ticket_id}>
                      <Link to={`/tickets/${t.ticket_id}`}>
                        <span className="estimate-badge">
                          {t.estimate_minutes !== null ? formatEstimate(t.estimate_minutes) : "?"}
                        </span>
                        <span className="attention-title">{t.title}</span>
                        <span className="muted slip-dates">
                          due {formatShortDate(t.due_at)} → done {formatShortDate(t.resolved_at)}
                        </span>
                        <span className="attention-reason is-overdue">
                          {formatSlipDays(t.slip_days)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <SlipTrend weeks={slip.weeks} />
        </>
      )}
      <p className="progress-note">
        Slip is days past the end of the due day, for Done tickets with a due date. Failed tickets
        don&apos;t count.
      </p>
    </section>
  );
}
