import { Link } from "react-router-dom";

import type { Forecast, Sprint } from "../sprints";
import { formatHours } from "../tickets";

const BAR_AREA_PX = 160;

/** Done hours per sprint, in the Velocity card's look, with the forecast's
 * velocity and the weekly capacity (scaled to a sprint) as lines. */
export function SprintVelocityCard({
  sprints,
  forecast,
  weeklyCapacity,
}: {
  sprints: Sprint[];
  forecast: Forecast;
  weeklyCapacity: number | null;
}) {
  const capacity = weeklyCapacity !== null ? weeklyCapacity * forecast.sprint_weeks : null;
  const velocity = forecast.basis === "history" ? forecast.velocity_hours : null;
  const doneOf = (s: Sprint) => (s.status === "Closed" ? (s.done_hours ?? 0) : s.done_now_hours);
  const max = Math.max(1, capacity ?? 0, velocity ?? 0, ...sprints.map(doneOf)) * 1.1;
  const lineBottom = (value: number) => (value / max) * BAR_AREA_PX;
  const columns = { gridTemplateColumns: `repeat(${Math.max(1, sprints.length)}, minmax(0, 1fr))` };
  const summary = sprints
    .map(
      (s) =>
        `Sprint ${s.number}: ${formatHours(doneOf(s))}${s.status === "Active" ? " so far" : ""}`,
    )
    .join("; ");

  return (
    <section className="card progress-card-wide" aria-labelledby="sprint-velocity-heading">
      <div className="chart-card-head">
        <h2 id="sprint-velocity-heading">Velocity · last {sprints.length} sprints</h2>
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
          aria-label={`Estimated hours done per sprint. ${summary}`}
        >
          {capacity !== null ? (
            <div className="velocity-line is-capacity" style={{ bottom: lineBottom(capacity) }} />
          ) : null}
          {velocity !== null ? (
            <div className="velocity-line is-velocity" style={{ bottom: lineBottom(velocity) }} />
          ) : null}
          <div className="bars progress-bars" style={columns}>
            {sprints.map((s) => (
              <div className="bar" key={s.id}>
                <span className="bar-total">{doneOf(s) > 0 ? formatHours(doneOf(s)) : ""}</span>
                <div className="bar-stack">
                  <div
                    className={s.status === "Closed" ? "bar-week" : "bar-week is-running"}
                    style={{ height: (doneOf(s) / max) * BAR_AREA_PX }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="bar-labels" aria-hidden="true" style={columns}>
          {sprints.map((s) => (
            <span key={s.id}>S{s.number}</span>
          ))}
        </div>
      </div>
      {velocity === null ? (
        <p className="progress-note">
          Your sprint velocity shows once three sprints have closed. Until then the forecast uses
          your weekly capacity.
        </p>
      ) : null}
    </section>
  );
}

/** What the next sprint is expected to hold and where that comes from. */
export function SprintForecastCard({
  forecast,
  planned,
}: {
  forecast: Forecast;
  planned: Sprint | null;
}) {
  const label = planned ? `Sprint ${planned.number} forecast` : "Next sprint forecast";
  const basis =
    forecast.basis === "history"
      ? `Median of the last ${forecast.closed_sprint_count} closed sprints`
      : forecast.basis === "capacity"
        ? "Weekly capacity × sprint length (fewer than 3 closed sprints)"
        : "Not enough to go on";
  return (
    <section className="card" aria-labelledby="forecast-heading">
      <div className="chart-card-head">
        <h2 id="forecast-heading">{label}</h2>
      </div>
      <div className="forecast-figure">
        <span className="kpi-value">
          {forecast.forecast_hours === null ? "—" : formatHours(forecast.forecast_hours)}
        </span>
        {forecast.low_hours !== null &&
        forecast.high_hours !== null &&
        forecast.basis === "history" ? (
          <span className="muted">
            likely {formatHours(forecast.low_hours)}–{formatHours(forecast.high_hours)}
          </span>
        ) : null}
      </div>
      <dl className="forecast-rows">
        <div>
          <dt>{basis}</dt>
          <dd>{forecast.velocity_hours === null ? "—" : formatHours(forecast.velocity_hours)}</dd>
        </div>
        <div>
          <dt>
            Adjustment
            {planned?.capacity_adjustment_note ? `: ${planned.capacity_adjustment_note}` : ""}
          </dt>
          <dd>
            {forecast.adjustment_hours === 0
              ? "None"
              : `${forecast.adjustment_hours > 0 ? "+" : ""}${formatHours(forecast.adjustment_hours)}`}
          </dd>
        </div>
        {planned ? (
          <div>
            <dt>Planned so far</dt>
            <dd>{formatHours(planned.scope_hours)}</dd>
          </div>
        ) : null}
      </dl>
      {forecast.basis === "none" ? (
        <p className="progress-note">
          <Link to="/settings#capacity">Set a weekly capacity</Link> to get a forecast before your
          first sprints close.
        </p>
      ) : (
        <p className="progress-note">
          Based on your history only. Ask ChatGPT to plan the sprint to adjust it for meetings,
          email or other work; that adjustment applies to one sprint.
        </p>
      )}
    </section>
  );
}
