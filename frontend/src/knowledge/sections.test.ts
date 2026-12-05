import { describe, expect, it } from "vitest";

import {
  createSlugger,
  getAtxHeadingTitle,
  getMaterialPath,
  getMaterialReference,
  getSlug,
} from "./sections";

describe("getSlug", () => {
  // The same cases as backend/tests/unit/knowledge/test_sections.py.
  it.each([
    ["Row versions", "row-versions"],
    ["The **xmin** horizon", "the-xmin-horizon"],
    ["§2 What it means: for the stats query?", "2-what-it-means-for-the-stats-query"],
    ["[Linked](https://example.com) heading", "linked-heading"],
    ["snake_case   and--dashes", "snake-case-and-dashes"],
    ["資料庫 索引", "資料庫-索引"],
    ["!!!", "section"],
  ])("slugs %s as %s", (text, slug) => {
    expect(getSlug(text)).toBe(slug);
  });
});

describe("sections", () => {
  it("reads ATX headings only", () => {
    expect(getAtxHeadingTitle("## Row versions ##")).toBe("Row versions");
    expect(getAtxHeadingTitle("#hashtag")).toBeNull();
    expect(getAtxHeadingTitle("Setext")).toBeNull();
  });

  it("numbers repeated slugs", () => {
    const slug = createSlugger();
    expect([slug("a"), slug("b"), slug("a"), slug("a")]).toEqual(["a", "b", "a-1", "a-2"]);
  });

  it("turns a material link into an app path", () => {
    const id = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
    expect(getMaterialPath(`material:${id}#the-xmin-horizon`)).toBe(
      `/knowledge/${id}#the-xmin-horizon`,
    );
    expect(getMaterialPath(`material:${id}`)).toBe(`/knowledge/${id}`);
    expect(getMaterialPath("material:nope")).toBeNull();
    expect(getMaterialReference(id, "MVCC [draft]")).toBe(`[MVCC \\[draft\\]](material:${id})`);
  });
});
