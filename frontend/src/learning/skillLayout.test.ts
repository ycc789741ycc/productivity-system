import { describe, expect, it } from "vitest";

import { COLUMN_GAP, LABEL_SPACE, NODE_SIZE, getRanks, getSkillLayout } from "./skillLayout";

const PATH = [
  { id: "programming", prerequisite_ids: [] },
  { id: "backend", prerequisite_ids: ["programming"] },
  { id: "databases", prerequisite_ids: ["programming"] },
  { id: "distributed", prerequisite_ids: ["backend", "databases"] },
  { id: "ai", prerequisite_ids: ["databases"] },
];

describe("getRanks", () => {
  it("puts each skill one row below its deepest prerequisite", () => {
    const ranks = getRanks(PATH);
    expect(Object.fromEntries(ranks)).toEqual({
      programming: 0,
      backend: 1,
      databases: 1,
      distributed: 2,
      ai: 2,
    });
  });

  it("treats a missing prerequisite as absent instead of failing", () => {
    expect(getRanks([{ id: "a", prerequisite_ids: ["gone"] }]).get("a")).toBe(0);
  });
});

describe("getSkillLayout", () => {
  it("places rows top to bottom and draws one edge per prerequisite", () => {
    const layout = getSkillLayout(PATH);
    const y = (id: string) => layout.positions.get(id)!.y;

    expect(y("programming")).toBeLessThan(y("backend"));
    expect(y("backend")).toBe(y("databases"));
    expect(y("distributed")).toBe(y("ai"));
    expect(layout.edges).toHaveLength(5);
    expect(layout.edges.map((e) => `${e.fromId}>${e.toId}`)).toContain("databases>ai");
  });

  it("orders a row by its prerequisites so lines cross less", () => {
    const layout = getSkillLayout(PATH);
    const x = (id: string) => layout.positions.get(id)!.x;

    // Distributed hangs between Backend and Databases, AI under Databases.
    expect(x("distributed")).toBeLessThan(x("ai"));
    expect(x("ai") - x("distributed")).toBe(COLUMN_GAP);
  });

  it("centers a lone root above a wider row", () => {
    const layout = getSkillLayout(PATH);
    const x = (id: string) => layout.positions.get(id)!.x;
    expect(x("programming")).toBe((x("backend") + x("databases")) / 2);
  });

  it("starts each line under its prerequisite's label and ends at the node's top", () => {
    const layout = getSkillLayout(PATH);
    for (const edge of layout.edges) {
      const from = layout.positions.get(edge.fromId)!;
      const to = layout.positions.get(edge.toId)!;
      expect(edge.y1).toBe(from.y + NODE_SIZE / 2 + LABEL_SPACE);
      expect(edge.y2).toBe(to.y - NODE_SIZE / 2);
    }
  });

  it("sizes the canvas to fit every node", () => {
    const layout = getSkillLayout(PATH);
    for (const pos of layout.positions.values()) {
      expect(pos.x).toBeLessThan(layout.width);
      expect(pos.y).toBeLessThan(layout.height);
    }
  });
});
