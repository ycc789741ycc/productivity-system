import { useState } from "react";
import { Link } from "react-router-dom";

import { useFlashcardStats } from "./queries";
import type { TagStats } from "./types";

const PALETTE = [
  "#3b82f6", // blue
  "#10b981", // green
  "#f59e0b", // amber
  "#ef4444", // red
  "#8b5cf6", // violet
  "#ec4899", // pink
  "#06b6d4", // cyan
  "#f97316", // orange
];

function buildDateRange(windowDays: number): string[] {
  // Use current UTC timestamp so "today" always matches the backend's
  // DATE_TRUNC('day', ... AT TIME ZONE 'UTC'). setHours(0,0,0,0) would
  // anchor to local midnight, which toISOString() converts back to UTC
  // and can land on yesterday for UTC+ timezones.
  const MS_PER_DAY = 86_400_000;
  const now = Date.now();
  return Array.from({ length: windowDays }, (_, i) =>
    new Date(now - (windowDays - 1 - i) * MS_PER_DAY).toISOString().slice(0, 10),
  );
}

interface LineChartProps {
  tags: TagStats[];
  windowDays: number;
}

function ReviewLineChart({ tags, windowDays }: LineChartProps) {
  const dates = buildDateRange(windowDays);

  // Build per-tag series: date → count, zero-filled.
  const series = tags.map((t) => {
    const byDate = new Map(t.days.map((d) => [d.date, d.total_reviews]));
    return { tag: t.tag, values: dates.map((d) => byDate.get(d) ?? 0) };
  });

  const maxVal = Math.max(1, ...series.flatMap((s) => s.values));

  // SVG layout
  const W = 600;
  const H = 220;
  const PAD = { top: 15, right: 20, bottom: 38, left: 44 };
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;

  const xPos = (i: number) => PAD.left + (i / Math.max(dates.length - 1, 1)) * plotW;
  const yPos = (v: number) => PAD.top + plotH - (v / maxVal) * plotH;

  const gridLines = 4;
  const yTicks = Array.from({ length: gridLines + 1 }, (_, i) =>
    Math.round((maxVal * i) / gridLines),
  );

  // X-axis label step: every day for week, every 5 for month
  const xLabelStep = windowDays <= 7 ? 1 : 5;

  const shortDate = (iso: string) => {
    const [, m, d] = iso.split("-");
    return `${m}/${d}`;
  };

  return (
    <div className="stats-chart-container">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }}>
        {/* Y gridlines */}
        {yTicks.map((tick) => {
          const y = yPos(tick);
          return (
            <g key={tick}>
              <line
                x1={PAD.left}
                y1={y}
                x2={W - PAD.right}
                y2={y}
                stroke="var(--border)"
                strokeWidth={1}
              />
              <text
                x={PAD.left - 6}
                y={y + 4}
                textAnchor="end"
                fontSize={10}
                fill="var(--muted, #6b7280)"
              >
                {tick}
              </text>
            </g>
          );
        })}

        {/* X axis labels */}
        {dates.map((d, i) => {
          if (i % xLabelStep !== 0 && i !== dates.length - 1) return null;
          return (
            <text
              key={d}
              x={xPos(i)}
              y={H - PAD.bottom + 16}
              textAnchor="middle"
              fontSize={10}
              fill="var(--muted, #6b7280)"
            >
              {shortDate(d)}
            </text>
          );
        })}

        {/* Data lines */}
        {series.map((s, si) => {
          const color = PALETTE[si % PALETTE.length];
          const points = s.values.map((v, i) => `${xPos(i)},${yPos(v)}`).join(" ");
          return (
            <g key={s.tag}>
              <polyline
                points={points}
                fill="none"
                stroke={color}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
              {s.values.map((v, i) => (
                <circle key={i} cx={xPos(i)} cy={yPos(v)} r={3} fill={color} />
              ))}
            </g>
          );
        })}

        {/* Axes */}
        <line
          x1={PAD.left}
          y1={PAD.top}
          x2={PAD.left}
          y2={H - PAD.bottom}
          stroke="var(--border)"
          strokeWidth={1}
        />
        <line
          x1={PAD.left}
          y1={H - PAD.bottom}
          x2={W - PAD.right}
          y2={H - PAD.bottom}
          stroke="var(--border)"
          strokeWidth={1}
        />
      </svg>

      {/* Legend */}
      <div className="row" style={{ flexWrap: "wrap", gap: "0.75rem", marginTop: "0.5rem" }}>
        {series.map((s, si) => (
          <span
            key={s.tag}
            className="muted"
            style={{ fontSize: "0.8rem", display: "flex", alignItems: "center", gap: "0.3rem" }}
          >
            <span
              style={{
                display: "inline-block",
                width: 12,
                height: 12,
                borderRadius: 2,
                background: PALETTE[si % PALETTE.length],
              }}
            />
            {s.tag === "__untagged__" ? "Untagged" : s.tag}
          </span>
        ))}
      </div>
    </div>
  );
}

function TagSummaryCard({ stats, color }: { stats: TagStats; color: string }) {
  const forgotCount = stats.total_reviews - stats.got_it_count;
  const gotItPct =
    stats.total_reviews > 0 ? Math.round((stats.got_it_count / stats.total_reviews) * 100) : 0;
  const displayName = stats.tag === "__untagged__" ? "Untagged" : stats.tag;

  return (
    <div className="card" style={{ borderTop: `3px solid ${color}` }}>
      <header className="row" style={{ justifyContent: "space-between" }}>
        <h3 style={{ margin: 0 }}>{displayName}</h3>
        <div className="row">
          {stats.streak > 0 && (
            <span className="badge badge-open" title="Consecutive days with reviews">
              🔥 {stats.streak}d streak
            </span>
          )}
          <span className="badge badge-done">{gotItPct}% got it</span>
        </div>
      </header>
      <div className="row" style={{ marginTop: "0.5rem", gap: "1.5rem" }}>
        <span className="muted" style={{ fontSize: "0.85rem" }}>
          <strong>{stats.total_reviews}</strong> reviews
        </span>
        <span className="muted" style={{ fontSize: "0.85rem" }}>
          <strong style={{ color: "var(--accent)" }}>{stats.got_it_count}</strong> got it
        </span>
        <span className="muted" style={{ fontSize: "0.85rem" }}>
          <strong style={{ color: "var(--danger)" }}>{forgotCount}</strong> forgot
        </span>
      </div>
    </div>
  );
}

export function FlashcardStatsPage() {
  const [windowDays, setWindowDays] = useState<7 | 30>(7);
  const stats = useFlashcardStats(windowDays);

  return (
    <div className="page">
      <header className="page-header row" style={{ justifyContent: "space-between" }}>
        <h1>Review Stats</h1>
        <div className="row">
          <button
            type="button"
            className={windowDays === 7 ? "" : "secondary"}
            onClick={() => setWindowDays(7)}
          >
            Week
          </button>
          <button
            type="button"
            className={windowDays === 30 ? "" : "secondary"}
            onClick={() => setWindowDays(30)}
          >
            Month
          </button>
          <Link to="/flashcards" className="button-link">
            <button type="button" className="secondary">
              Back
            </button>
          </Link>
        </div>
      </header>

      {stats.isPending ? (
        <p className="loading">Loading stats…</p>
      ) : stats.error ? (
        <p className="error" role="alert">
          {stats.error.detail ?? "Could not load stats."}
        </p>
      ) : stats.data.tags.length === 0 ? (
        <div className="card">
          <p className="muted">
            No reviews recorded in the last {windowDays === 7 ? "7 days" : "30 days"}.
          </p>
          <p className="muted" style={{ fontSize: "0.85rem" }}>
            Complete a review session to see your statistics here.
          </p>
        </div>
      ) : (
        <>
          <div className="card">
            <ReviewLineChart tags={stats.data.tags} windowDays={windowDays} />
          </div>
          <div className="flashcard-list" style={{ marginTop: "1rem" }}>
            {stats.data.tags.map((tagStats, i) => (
              <TagSummaryCard
                key={tagStats.tag}
                stats={tagStats}
                color={PALETTE[i % PALETTE.length]!}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
