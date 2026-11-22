import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeGoal } from "../test/learning";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { GoalsPage } from "./GoalsPage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function summary(overrides: Parameters<typeof makeGoal>[0] = {}) {
  const { skills: _skills, ...rest } = makeGoal(overrides);
  return rest;
}

describe("GoalsPage", () => {
  it("links each goal to its map and flags drafts waiting for review", async () => {
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-goals": {
          items: [
            summary({
              id: "g2",
              title: "Postgres internals",
              status: "Draft",
              completed_count: 0,
              awaiting_count: 0,
            }),
            summary(),
          ],
        },
      }),
    );
    renderWithProviders(<GoalsPage />);

    expect(
      await screen.findByText(
        /A learning map from ChatGPT is waiting for review: “Postgres internals”/,
      ),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: /Software engineering path/ })).toHaveAttribute(
      "href",
      "/learn/goals/g1",
    );
    expect(screen.getByRole("link", { name: /Postgres internals/ })).toHaveTextContent("Draft");
    expect(screen.getByText("1 awaiting evaluation")).toBeVisible();
  });

  it("explains how to start when there are no goals", async () => {
    fetchMock.mockImplementation(routeFetch({ "GET /api/v1/learning-goals": { items: [] } }));
    renderWithProviders(<GoalsPage />);

    expect(await screen.findByRole("heading", { name: "No learning goals yet" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "How a goal flows" })).toBeVisible();
  });
});
