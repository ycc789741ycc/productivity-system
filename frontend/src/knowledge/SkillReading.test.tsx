import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeMaterialSummary } from "../test/knowledge";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { SkillReading } from "./SkillReading";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const INDEXES = makeMaterialSummary({ id: "m1", title: "Indexes" });

describe("SkillReading", () => {
  it("asks for reading when a skill has none, and adds a material from the library", async () => {
    let reading: (typeof INDEXES)[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/materials": (_: unknown, url: URL) =>
          url.searchParams.get("learning_skill_id")
            ? { items: reading, total: reading.length }
            : { items: [INDEXES], total: 1 },
        "PUT /api/v1/learning-skills/s1/materials/m1": () => {
          reading = [INDEXES];
          return undefined;
        },
      }),
    );
    renderWithProviders(<SkillReading skillId="s1" />);

    expect(await screen.findByText(/No reading yet/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Add material" }));
    await userEvent.click(await screen.findByRole("button", { name: "Indexes" }));

    expect(await screen.findByRole("link", { name: "Indexes" })).toHaveAttribute(
      "href",
      "/knowledge/m1",
    );
    expect(screen.getByRole("heading", { name: "Reading · 0 of 1 read" })).toBeVisible();
  });

  it("removes a material from the reading list", async () => {
    let reading = [INDEXES];
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/materials": () => ({ items: reading, total: reading.length }),
        "DELETE /api/v1/learning-skills/s1/materials/m1": () => {
          reading = [];
          return undefined;
        },
      }),
    );
    renderWithProviders(<SkillReading skillId="s1" />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Remove Indexes from the reading list" }),
    );

    expect(await screen.findByText(/No reading yet/)).toBeVisible();
  });
});
