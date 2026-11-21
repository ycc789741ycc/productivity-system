import { useState } from "react";
import { Link } from "react-router-dom";

import { useFlashcardStats } from "./queries";
import { getDailySeries, getGotItRate, getTagDisplayName } from "./statsSummary";
import type { DailyStats, OverallStats, TagStats } from "./types";

const BAR_AREA_PX = 180;

function dayLabel(iso: string, isToday: boolean, windowDays: number): string {
  if (isToday) return "Today";
  const d = new Date(`${iso}T00:00:00Z`);
  return windowDays <= 7
    ? d.toLocaleDateString(undefined, { weekday: "short", timeZone: "UTC" })
    : d.toLocaleDateString(undefined, { month: "numeric", day: "numeric", timeZone: "UTC" });
}

function ReviewBars({ series, windowDays }: { series: DailyStats[]; windowDays: number }) {
  const max = Math.max(1, ...series.map((d) => d.total_reviews));
  // Label every day for a week; every fifth day (plus today) for a month.
  const labelEvery = windowDays <= 7 ? 1 : 5;
  const summary = series
    .map((d) => `${d.date}: ${d.got_it_count} got it, ${d.forgot_count} forgot`)
    .join("; ");
  return (
    <div className="stats-chart-container">
      <div
        className="bars"
        role="img"
        aria-label={`Reviews per day. ${summary}`}
        style={{ gridTemplateColumns: `repeat(${series.length}, minmax(0, 1fr))` }}
      >
        {series.map((d) => (
          <div className="bar" key={d.date}>
            {windowDays <= 7 && d.total_reviews > 0 ? (
              <span className="bar-total">{d.total_reviews}</span>
            ) : null}
            <div
              className="bar-stack"
              title={`${d.got_it_count} got it · ${d.forgot_count} forgot`}
            >
              <div
                className="bar-forgot"
                style={{ height: (d.forgot_count / max) * BAR_AREA_PX }}
              />
              <div className="bar-got" style={{ height: (d.got_it_count / max) * BAR_AREA_PX }} />
            </div>
          </div>
        ))}
      </div>
      <div
        className="bar-labels"
        aria-hidden="true"
        style={{ gridTemplateColumns: `repeat(${series.length}, minmax(0, 1fr))` }}
      >
        {series.map((d, i) => {
          const isToday = i === series.length - 1;
          const show = isToday || (series.length - 1 - i) % labelEvery === 0;
          return <span key={d.date}>{show ? dayLabel(d.date, isToday, windowDays) : ""}</span>;
        })}
      </div>
    </div>
  );
}

function TagRow({ stats }: { stats: TagStats }) {
  const rate = getGotItRate(stats);
  const forgot = stats.total_reviews - stats.got_it_count;
  return (
    <div className="tag-row">
      <span className="tag-row-name">{getTagDisplayName(stats.tag)}</span>
      <div className="tag-row-rate">
        <div className="progress" aria-hidden="true">
          <div className="progress-fill" style={{ width: `${rate}%` }} />
        </div>
        <span>{rate}% got it</span>
      </div>
      <span title={`${stats.got_it_count} got it · ${forgot} forgot`}>
        {stats.total_reviews} reviews
      </span>
      <span title="Consecutive days with reviews">
        {stats.streak > 0 ? `${stats.streak}-day streak` : "No streak"}
      </span>
    </div>
  );
}

function Kpis({ overall, windowLabel }: { overall: OverallStats; windowLabel: string }) {
  const rate = getGotItRate(overall);
  const kpis = [
    { label: "Reviews", value: String(overall.total_reviews), sub: `last ${windowLabel}` },
    {
      label: "Got it rate",
      value: `${rate}%`,
      sub: `${overall.got_it_count} got it · ${overall.forgot_count} forgot`,
    },
    {
      label: "Streak",
      value: `${overall.streak} day${overall.streak === 1 ? "" : "s"}`,
      sub: overall.streak > 0 ? "reviewed every day" : "review today to start one",
    },
    {
      label: "Completed",
      value: String(overall.completed_count),
      sub: "cards reached their last step",
    },
  ];
  return (
    <dl className="kpi-grid">
      {kpis.map((k) => (
        <div className="kpi" key={k.label}>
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

export function FlashcardStatsPage() {
  const [windowDays, setWindowDays] = useState<7 | 30>(7);
  const stats = useFlashcardStats(windowDays);
  const windowLabel = windowDays === 7 ? "7 days" : "30 days";

  return (
    <div className="page">
      <header className="page-header">
        <div className="page-title">
          <h1>Stats</h1>
          <span className="page-subtitle">Last {windowLabel}</span>
        </div>
        <div className="segmented" role="group" aria-label="Window">
          <button type="button" aria-pressed={windowDays === 7} onClick={() => setWindowDays(7)}>
            7 days
          </button>
          <button type="button" aria-pressed={windowDays === 30} onClick={() => setWindowDays(30)}>
            30 days
          </button>
        </div>
      </header>

      {stats.isPending ? (
        <p className="loading">Loading stats…</p>
      ) : stats.error ? (
        <p className="error" role="alert">
          {stats.error.detail ?? "Could not load stats."}
        </p>
      ) : stats.data.overall.total_reviews === 0 ? (
        <div className="card empty-state">
          <h2>No reviews yet</h2>
          <p className="muted" style={{ margin: 0 }}>
            Nothing was reviewed in the last {windowLabel}. Finish a review session to see your
            progress here.
          </p>
          <Link to="/flashcards/review" className="button">
            Start review
          </Link>
        </div>
      ) : (
        <>
          <Kpis overall={stats.data.overall} windowLabel={windowLabel} />
          <section className="card" aria-labelledby="per-day-heading">
            <div className="chart-card-head">
              <h2 id="per-day-heading">Reviews per day</h2>
              <span className="legend-item">
                <span className="legend-dot bar-got" aria-hidden="true" />
                Got it
              </span>
              <span className="legend-item">
                <span className="legend-dot bar-forgot" aria-hidden="true" />
                Forgot
              </span>
            </div>
            <ReviewBars
              series={getDailySeries(stats.data.overall.days, windowDays, new Date())}
              windowDays={windowDays}
            />
          </section>
          <section className="card tag-rows" aria-labelledby="by-tag-heading">
            <h2 id="by-tag-heading">By tag</h2>
            {stats.data.tags.map((t) => (
              <TagRow key={t.tag} stats={t} />
            ))}
          </section>
        </>
      )}
    </div>
  );
}
