/**
 * Places a skill map on a grid for the skill tree (ADR 0009).
 *
 * Each skill sits one row below its deepest prerequisite (its rank is the
 * longest chain of prerequisites under it). Within a row, skills are ordered
 * by the mean position of their prerequisites, so lines cross as little as a
 * simple pass allows. Pure: no DOM, no React.
 */

export const NODE_SIZE = 64;
export const COLUMN_GAP = 190;
export const ROW_GAP = 150;
/** Room around the graph for labels under the bottom row and at the edges. */
export const MARGIN = 80;
/** Height of a node's label under it; lines leave below the label. */
export const LABEL_SPACE = 30;

export interface LayoutSkill {
  id: string;
  prerequisite_ids: string[];
}

export interface NodePosition {
  /** Center of the node. */
  x: number;
  y: number;
  rank: number;
}

export interface LayoutEdge {
  fromId: string;
  toId: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface SkillLayout {
  positions: Map<string, NodePosition>;
  edges: LayoutEdge[];
  width: number;
  height: number;
}

export function getRanks(skills: LayoutSkill[]): Map<string, number> {
  const byId = new Map(skills.map((s) => [s.id, s]));
  const ranks = new Map<string, number>();
  const visiting = new Set<string>();

  function getRank(id: string): number {
    const known = ranks.get(id);
    if (known !== undefined) return known;
    const skill = byId.get(id);
    // A prerequisite outside the map, or a loop the server would have
    // refused, is treated as a root rather than breaking the page.
    if (!skill || visiting.has(id)) return 0;
    visiting.add(id);
    const required = skill.prerequisite_ids.filter((r) => byId.has(r));
    const rank = required.length ? 1 + Math.max(...required.map(getRank)) : 0;
    visiting.delete(id);
    ranks.set(id, rank);
    return rank;
  }

  skills.forEach((s) => getRank(s.id));
  return ranks;
}

export function getSkillLayout(skills: LayoutSkill[]): SkillLayout {
  const ranks = getRanks(skills);
  const rows: LayoutSkill[][] = [];
  skills.forEach((skill) => {
    const rank = ranks.get(skill.id) ?? 0;
    (rows[rank] ??= []).push(skill);
  });

  const columnOf = new Map<string, number>();
  const widest = Math.max(1, ...rows.map((row) => row?.length ?? 0));
  rows.forEach((row, rank) => {
    if (!row) return;
    const getMean = (skill: LayoutSkill) => {
      const known = skill.prerequisite_ids.map((r) => columnOf.get(r)).filter((c) => c != null);
      return known.length ? known.reduce((a, b) => a + b, 0) / known.length : 0;
    };
    const ordered = rank === 0 ? row : [...row].sort((a, b) => getMean(a) - getMean(b));
    // Center each row under the widest one.
    const offset = (widest - ordered.length) / 2;
    ordered.forEach((skill, index) => columnOf.set(skill.id, offset + index));
  });

  const positions = new Map<string, NodePosition>();
  skills.forEach((skill) => {
    const rank = ranks.get(skill.id) ?? 0;
    positions.set(skill.id, {
      x: MARGIN + (columnOf.get(skill.id) ?? 0) * COLUMN_GAP + NODE_SIZE / 2,
      y: MARGIN / 2 + rank * ROW_GAP + NODE_SIZE / 2,
      rank,
    });
  });

  const edges: LayoutEdge[] = [];
  skills.forEach((skill) => {
    const to = positions.get(skill.id);
    skill.prerequisite_ids.forEach((fromId) => {
      const from = positions.get(fromId);
      if (!from || !to) return;
      // From under the prerequisite's label to the top of the dependent node,
      // so a line never crosses a label.
      edges.push({
        fromId,
        toId: skill.id,
        x1: from.x,
        y1: from.y + NODE_SIZE / 2 + LABEL_SPACE,
        x2: to.x,
        y2: to.y - NODE_SIZE / 2,
      });
    });
  });

  return {
    positions,
    edges,
    width: MARGIN * 2 + (widest - 1) * COLUMN_GAP + NODE_SIZE,
    height: MARGIN * 1.5 + (rows.length - 1) * ROW_GAP + NODE_SIZE,
  };
}
