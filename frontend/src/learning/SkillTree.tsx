import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";

import { Icon, type IconName } from "../Icon";
import { NODE_SIZE, getSkillLayout } from "./skillLayout";
import type { Skill, SkillStatus } from "./types";

const MIN_ZOOM = 0.5;
const MAX_ZOOM = 2;
const ZOOM_STEP = 0.2;
/** Pointer travel, in px, before a press counts as a pan instead of a click. */
const DRAG_THRESHOLD = 4;

const STATUS_LOOK: Record<SkillStatus, { className: string; icon: IconName }> = {
  Completed: { className: "is-completed", icon: "check" },
  "Awaiting evaluation": { className: "is-awaiting", icon: "hourglass" },
  Available: { className: "is-available", icon: "sparkle" },
  Locked: { className: "is-locked", icon: "lock" },
};

interface Props {
  skills: Skill[];
  selectedId: string | null;
  onSelect: (skillId: string) => void;
}

interface View {
  zoom: number;
  x: number;
  y: number;
}

const HOME: View = { zoom: 1, x: 0, y: 0 };

function getEdgeClass(from: SkillStatus, to: SkillStatus): string {
  if (from !== "Completed") return "skill-edge is-locked";
  return to === "Completed" ? "skill-edge is-done" : "skill-edge is-open";
}

export function SkillTree({ skills, selectedId, onSelect }: Props) {
  const layout = useMemo(() => getSkillLayout(skills), [skills]);
  const byId = useMemo(() => new Map(skills.map((s) => [s.id, s])), [skills]);
  const [view, setView] = useState<View>(HOME);
  const viewportRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; viewX: number; viewY: number } | null>(null);
  const hasDragged = useRef(false);
  const [isDragging, setDragging] = useState(false);

  // React's wheel listener is passive, so it cannot stop the page scrolling.
  useEffect(() => {
    const node = viewportRef.current;
    if (!node) return;
    function onWheel(event: WheelEvent) {
      event.preventDefault();
      setView((v) => ({
        ...v,
        zoom: Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.zoom * (event.deltaY < 0 ? 1.1 : 0.9))),
      }));
    }
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, []);

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    drag.current = { x: event.clientX, y: event.clientY, viewX: view.x, viewY: view.y };
    hasDragged.current = false;
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (!start) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (!hasDragged.current && Math.abs(dx) + Math.abs(dy) < DRAG_THRESHOLD) return;
    hasDragged.current = true;
    setDragging(true);
    setView((v) => ({ ...v, x: start.viewX + dx, y: start.viewY + dy }));
  }

  function onPointerEnd() {
    drag.current = null;
    setDragging(false);
  }

  function zoomBy(step: number) {
    setView((v) => ({
      ...v,
      zoom: Math.round(Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.zoom + step)) * 10) / 10,
    }));
  }

  return (
    <section className="skill-tree" aria-label="Skill tree">
      <div
        ref={viewportRef}
        className={isDragging ? "skill-tree-viewport is-dragging" : "skill-tree-viewport"}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerLeave={onPointerEnd}
      >
        <div
          className="skill-tree-world"
          style={{
            width: layout.width,
            height: layout.height,
            // Centered horizontally, then panned and zoomed around its top middle.
            transform: `translate(calc(-50% + ${view.x}px), ${view.y}px) scale(${view.zoom})`,
          }}
        >
          <svg
            className="skill-tree-edges"
            width={layout.width}
            height={layout.height}
            aria-hidden="true"
          >
            {layout.edges.map((edge) => {
              const from = byId.get(edge.fromId);
              const to = byId.get(edge.toId);
              if (!from || !to) return null;
              return (
                <line
                  key={`${edge.fromId}-${edge.toId}`}
                  className={getEdgeClass(from.status, to.status)}
                  x1={edge.x1}
                  y1={edge.y1}
                  x2={edge.x2}
                  y2={edge.y2}
                />
              );
            })}
          </svg>
          {skills.map((skill) => {
            const pos = layout.positions.get(skill.id);
            if (!pos) return null;
            const look = STATUS_LOOK[skill.status];
            const isSelected = skill.id === selectedId;
            return (
              <div
                key={skill.id}
                className="skill-node-wrap"
                style={{ left: pos.x - 70, top: pos.y - NODE_SIZE / 2 }}
              >
                <button
                  type="button"
                  className={`skill-node ${look.className}${isSelected ? " is-selected" : ""}`}
                  aria-pressed={isSelected}
                  aria-label={`${skill.title}, ${skill.status}`}
                  onClick={() => {
                    if (!hasDragged.current) onSelect(skill.id);
                  }}
                >
                  <Icon name={look.icon} size={26} />
                </button>
                <span className={isSelected ? "skill-node-label is-selected" : "skill-node-label"}>
                  {skill.title}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <ul className="skill-tree-legend" aria-label="Legend">
        {(Object.keys(STATUS_LOOK) as SkillStatus[]).map((status) => (
          <li key={status}>
            <span className={`skill-legend-dot ${STATUS_LOOK[status].className}`} />
            {status}
          </li>
        ))}
      </ul>

      <div className="skill-tree-zoom" role="group" aria-label="Zoom">
        <button
          type="button"
          className="secondary"
          onClick={() => zoomBy(ZOOM_STEP)}
          aria-label="Zoom in"
        >
          +
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => zoomBy(-ZOOM_STEP)}
          aria-label="Zoom out"
        >
          −
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => setView(HOME)}
          aria-label="Reset view"
        >
          Fit
        </button>
        <span className="muted">{Math.round(view.zoom * 100)}%</span>
      </div>
    </section>
  );
}
