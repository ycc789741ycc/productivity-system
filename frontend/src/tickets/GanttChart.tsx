import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { Ticket, TicketStatus } from "./types";

const ROW_HEIGHT = 32;
const HEADER_HEIGHT = 44;
const LABEL_WIDTH = 220;
const PX_PER_DAY = 22;
const DEFAULT_SPAN_DAYS = 7;
const DAY_MS = 86_400_000;

const STATUS_COLORS: Record<TicketStatus, { bar: string; stroke: string; text: string }> = {
  Open: { bar: "#dbeafe", stroke: "#60a5fa", text: "#1e3a8a" },
  Doing: { bar: "#fef3c7", stroke: "#f59e0b", text: "#78350f" },
  Done: { bar: "#dcfce7", stroke: "#34d399", text: "#14532d" },
  Failed: { bar: "#fee2e2", stroke: "#f87171", text: "#7f1d1d" },
};

function startOfUtcDay(ms: number): number {
  return Math.floor(ms / DAY_MS) * DAY_MS;
}

interface Span {
  start: number;
  end: number;
}

function spanOf(t: Ticket): Span {
  const s = new Date(t.start_at).getTime();
  const e = t.due_at ? new Date(t.due_at).getTime() : s + DEFAULT_SPAN_DAYS * DAY_MS;
  return { start: s, end: Math.max(e, s + DAY_MS) };
}

/** Depth-first walk so children sit immediately below their parent. */
function flattenHierarchy(tickets: Ticket[]): Ticket[] {
  const byParent = new Map<string | null, Ticket[]>();
  for (const t of tickets) {
    const key = t.parent_id;
    const arr = byParent.get(key);
    if (arr) arr.push(t);
    else byParent.set(key, [t]);
  }
  for (const arr of byParent.values()) {
    arr.sort((a, b) => {
      const d = new Date(a.start_at).getTime() - new Date(b.start_at).getTime();
      return d !== 0 ? d : a.title.localeCompare(b.title);
    });
  }
  const out: Ticket[] = [];
  const visited = new Set<string>();
  const walk = (parentId: string | null): void => {
    for (const t of byParent.get(parentId) ?? []) {
      if (visited.has(t.id)) continue;
      visited.add(t.id);
      out.push(t);
      walk(t.id);
    }
  };
  walk(null);
  // Orphans: parent_id points outside the loaded set. Treat them as roots so
  // they still appear.
  for (const t of tickets) {
    if (!visited.has(t.id)) {
      visited.add(t.id);
      out.push(t);
      walk(t.id);
    }
  }
  return out;
}

interface Props {
  tickets: Ticket[];
}

export function GanttChart({ tickets }: Props) {
  const navigate = useNavigate();
  const sorted = useMemo(() => flattenHierarchy(tickets), [tickets]);

  const timeline = useMemo(() => {
    if (sorted.length === 0) return null;
    let min = Number.POSITIVE_INFINITY;
    let max = Number.NEGATIVE_INFINITY;
    for (const t of sorted) {
      const s = spanOf(t);
      if (s.start < min) min = s.start;
      if (s.end > max) max = s.end;
    }
    const start = startOfUtcDay(min);
    const end = startOfUtcDay(max) + DAY_MS;
    return { start, end, days: Math.max(1, Math.round((end - start) / DAY_MS)) };
  }, [sorted]);

  if (!timeline) {
    return <p className="muted">No tickets to display. Create one and the Gantt will fill in.</p>;
  }

  const width = LABEL_WIDTH + timeline.days * PX_PER_DAY;
  const height = HEADER_HEIGHT + sorted.length * ROW_HEIGHT;

  const xForMs = (ms: number): number =>
    LABEL_WIDTH + ((ms - timeline.start) / DAY_MS) * PX_PER_DAY;

  const todayX = xForMs(Date.now());

  return (
    <div className="gantt-scroll">
      <svg
        width={width}
        height={height}
        className="gantt"
        role="img"
        aria-label="Ticket schedule and dependencies"
      >
        <defs>
          <marker
            id="gantt-arrowhead"
            markerWidth="8"
            markerHeight="8"
            refX="6"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L0,6 L6,3 z" fill="#6b7280" />
          </marker>
        </defs>

        {/* Row stripes for legibility. */}
        {sorted.map((t, i) => (
          <rect
            key={`bg-${t.id}`}
            x={LABEL_WIDTH}
            y={HEADER_HEIGHT + i * ROW_HEIGHT}
            width={width - LABEL_WIDTH}
            height={ROW_HEIGHT}
            fill={i % 2 === 0 ? "#fafbfc" : "#ffffff"}
          />
        ))}

        {/* Vertical day lines + weekly labels. */}
        {Array.from({ length: timeline.days + 1 }, (_, i) => {
          const x = LABEL_WIDTH + i * PX_PER_DAY;
          return (
            <line
              key={`v-${i}`}
              x1={x}
              x2={x}
              y1={HEADER_HEIGHT}
              y2={height}
              stroke={i % 7 === 0 ? "#e3e6ea" : "#f3f4f6"}
              strokeWidth={1}
            />
          );
        })}
        {Array.from({ length: timeline.days }, (_, i) => {
          if (i % 7 !== 0) return null;
          const date = new Date(timeline.start + i * DAY_MS);
          return (
            <text
              key={`label-${i}`}
              x={LABEL_WIDTH + i * PX_PER_DAY + 4}
              y={HEADER_HEIGHT - 12}
              fontSize="10"
              fill="#6b7280"
            >
              {date.toLocaleDateString(undefined, {
                month: "short",
                day: "numeric",
              })}
            </text>
          );
        })}

        {/* "Today" guide. */}
        {todayX >= LABEL_WIDTH && todayX <= width ? (
          <g>
            <line
              x1={todayX}
              x2={todayX}
              y1={HEADER_HEIGHT - 4}
              y2={height}
              stroke="#dc2626"
              strokeWidth={1}
              strokeDasharray="4 3"
            />
            <text x={todayX + 4} y={HEADER_HEIGHT - 28} fontSize="10" fill="#dc2626">
              today
            </text>
          </g>
        ) : null}

        {/* Bars + row labels. */}
        {sorted.map((t, i) => {
          const span = spanOf(t);
          const x = xForMs(span.start);
          const w = Math.max(10, xForMs(span.end) - x);
          const rowY = HEADER_HEIGHT + i * ROW_HEIGHT;
          const c = STATUS_COLORS[t.status];
          const indent = t.parent_id ? 12 : 0;

          return (
            <g key={t.id}>
              <foreignObject x={4} y={rowY} width={LABEL_WIDTH - 8} height={ROW_HEIGHT}>
                <Link
                  to={`/tickets/${t.id}`}
                  className="gantt-row-label"
                  style={{ paddingLeft: indent }}
                >
                  {t.title}
                </Link>
              </foreignObject>

              <rect
                x={x}
                y={rowY + 6}
                width={w}
                height={ROW_HEIGHT - 12}
                rx={4}
                fill={c.bar}
                stroke={c.stroke}
                style={{ cursor: "pointer" }}
                onClick={() => navigate(`/tickets/${t.id}`)}
              >
                <title>{`${t.title} (${t.status})`}</title>
              </rect>
              {w > 40 ? (
                <text
                  x={x + 6}
                  y={rowY + ROW_HEIGHT / 2 + 4}
                  fontSize="10"
                  fill={c.text}
                  pointerEvents="none"
                >
                  {t.status}
                </text>
              ) : null}
            </g>
          );
        })}

        {/* Dependency arrows from parent's right edge to child's left edge. */}
        {sorted.map((t, i) => {
          if (!t.parent_id) return null;
          const parentIdx = sorted.findIndex((x) => x.id === t.parent_id);
          if (parentIdx < 0) return null;
          const childSpan = spanOf(t);
          const parentSpan = spanOf(sorted[parentIdx]!);
          const px = xForMs(parentSpan.end);
          const py = HEADER_HEIGHT + parentIdx * ROW_HEIGHT + ROW_HEIGHT / 2;
          const cx = xForMs(childSpan.start);
          const cy = HEADER_HEIGHT + i * ROW_HEIGHT + ROW_HEIGHT / 2;
          // Step path: out from parent, vertical to child row, in to child.
          const knee = Math.max(px + 8, cx - 8);
          return (
            <path
              key={`arrow-${t.id}`}
              d={`M ${px} ${py} L ${knee} ${py} L ${knee} ${cy} L ${cx} ${cy}`}
              stroke="#6b7280"
              strokeWidth={1}
              fill="none"
              markerEnd="url(#gantt-arrowhead)"
            />
          );
        })}
      </svg>
    </div>
  );
}
