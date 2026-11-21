import { useState } from "react";
import { Link } from "react-router-dom";

import { useFlashcardStats } from "./queries";
import { getGotItRate, getTagDisplayName, getTagHighlights } from "./statsSummary";
import type { TagStats } from "./types";

// Topic series colors, chosen to stay distinguishable by lightness as well
// as hue against the white chart surface.
const PALETTE = [
  "#3448c5", // indigo (accent)
  "#e8833a", // orange
  "#0f8b8d", // teal
  "#b5487a", // plum
  "#b7861f", // ochre
  "#5f6573", // slate
  "#2f6feb", // blue
  "#1e7f4f", // green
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
              <text x={PAD.left - 6} y={y + 4} textAnchor="end" fontSize={10} fill="var(--muted)">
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
              fill="var(--muted)"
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
      <div className="legend" style={{ marginTop: "0.5rem" }}>
        {series.map((s, si) => (
          <span key={s.tag} className="legend-item">
            <span
              style={{
                display: "inline-block",
                width: 12,
                height: 12,
                borderRadius: 2,
                background: PALETTE[si % PALETTE.length],
              }}
            />
            {getTagDisplayName(s.tag)}
          </span>
        ))}
      </div>
    </div>
  );
}

function TagRow({ stats, color }: { stats: TagStats; color: string }) {
  const rate = getGotItRate(stats);
  const forgot = stats.total_reviews - stats.got_it_count;
  return (
    <div className="tag-row">
      <span className="tag-row-name">
        <span
          aria-hidden="true"
          style={{
            display: "inline-block",
            width: 10,
            height: 10,
            borderRadius: 2,
            background: color,
            marginRight: 8,
          }}
        />
        {getTagDisplayName(stats.tag)}
      </span>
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
      ) : stats.data.tags.length === 0 ? (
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
        <StatsBody tags={stats.data.tags} windowDays={windowDays} />
      )}
    </div>
  );
}

function StatsBody({ tags, windowDays }: { tags: TagStats[]; windowDays: number }) {
  const h = getTagHighlights(tags);
  const kpis = [
    { label: "Topics reviewed", value: String(h.topicCount), sub: "tags with at least one review" },
    {
      label: "Longest streak",
      value: h.longestStreak ? `${h.longestStreak.streak} days` : "—",
      sub: h.longestStreak ? h.longestStreak.tag : "no streak running",
    },
    {
      label: "Most reviewed",
      value: h.busiest ? String(h.busiest.reviews) : "—",
      sub: h.busiest ? h.busiest.tag : "",
    },
    {
      label: "Needs attention",
      value: h.weakest ? `${h.weakest.rate}%` : "—",
      sub: h.weakest ? `got-it rate · ${h.weakest.tag}` : "",
    },
  ];
  return (
    <>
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
      <section className="card" aria-labelledby="per-day-heading">
        <div className="chart-card-head">
          <h2 id="per-day-heading">Reviews per day</h2>
        </div>
        <ReviewLineChart tags={tags} windowDays={windowDays} />
      </section>
      <section className="card tag-rows" aria-labelledby="by-tag-heading">
        <h2 id="by-tag-heading">By tag</h2>
        {tags.map((t, i) => (
          <TagRow key={t.tag} stats={t} color={PALETTE[i % PALETTE.length]!} />
        ))}
      </section>
    </>
  );
}
