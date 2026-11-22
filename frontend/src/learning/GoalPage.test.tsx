import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeGoal, makeSkill } from "../test/learning";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { GoalPage } from "./GoalPage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function renderGoal() {
  return renderWithProviders(
    <Routes>
      <Route path="/learn/goals/:id" element={<GoalPage />} />
    </Routes>,
    { initialEntries: ["/learn/goals/g1"] },
  );
}

describe("GoalPage", () => {
  it("draws every skill with its status and opens the next one to learn", async () => {
    fetchMock.mockImplementation(routeFetch({ "GET /api/v1/learning-goals/g1": makeGoal() }));
    renderGoal();

    const tree = await screen.findByRole("region", { name: "Skill tree" });
    for (const name of [
      "Programming, Completed",
      "Backend, Available",
      "Databases, Awaiting evaluation",
      "Distributed Systems, Locked",
      "AI Engineering, Locked",
    ]) {
      expect(within(tree).getByRole("button", { name })).toBeVisible();
    }
    // The first available skill is selected and its test is one click away.
    const panel = screen.getByRole("complementary", { name: "Skill details" });
    expect(within(panel).getByRole("heading", { name: "Backend" })).toBeVisible();
    expect(within(panel).getByRole("link", { name: "Take test" })).toHaveAttribute(
      "href",
      "/learn/skills/backend/test",
    );
  });

  it("explains what a locked skill is waiting for", async () => {
    fetchMock.mockImplementation(routeFetch({ "GET /api/v1/learning-goals/g1": makeGoal() }));
    renderGoal();

    await userEvent.click(
      await screen.findByRole("button", { name: "Distributed Systems, Locked" }),
    );

    const panel = screen.getByRole("complementary", { name: "Skill details" });
    expect(within(panel).getByRole("button", { name: "Take test" })).toBeDisabled();
    expect(within(panel).getByText("Pass Backend and Databases first.")).toBeVisible();
    expect(within(panel).getByText("Awaiting evaluation", { selector: "span" })).toBeVisible();
  });

  it("shows past attempts and the results table", async () => {
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-goals/g1": makeGoal(),
        "GET /api/v1/learning-skills/programming/attempts": {
          items: [
            {
              id: "a1",
              status: "Passed",
              grader: "ChatGPT",
              points: 5,
              max_points: 6,
              created_at: "2026-11-10T09:00:00Z",
              resolved_at: "2026-11-10T10:00:00Z",
              learning_skill_id: "programming",
              skill_title: "Programming",
              answers: [],
            },
          ],
        },
      }),
    );
    renderGoal();

    await userEvent.click(await screen.findByRole("button", { name: "Programming, Completed" }));
    expect(await screen.findByRole("button", { name: /Attempt 1/ })).toHaveTextContent(
      "Passed · 5/6 · 83%",
    );
    expect(screen.getByRole("link", { name: "Retake test" })).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Results" }));
    const table = screen.getByRole("table");
    const row = within(table).getByRole("row", { name: /Programming/ });
    expect(row).toHaveTextContent("Completed");
    expect(row).toHaveTextContent("5/6 · 83%");
  });

  it("lets the user accept a draft map", async () => {
    let accepted = false;
    const draft = makeGoal({
      status: "Draft",
      skills: [makeSkill({ status: "Locked" })],
      skill_count: 1,
      completed_count: 0,
      awaiting_count: 0,
      available_count: 0,
    });
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-goals/g1": () => (accepted ? makeGoal() : draft),
        "POST /api/v1/learning-goals/g1/accept": () => {
          accepted = true;
          return makeGoal();
        },
      }),
    );
    renderGoal();

    const banner = await screen.findByRole("region", { name: "Draft map" });
    expect(screen.getByText("Accept the map to start learning.")).toBeVisible();
    await userEvent.click(within(banner).getByRole("button", { name: "Accept map" }));

    expect(await screen.findByRole("button", { name: "Backend, Available" })).toBeVisible();
    expect(screen.queryByRole("region", { name: "Draft map" })).toBeNull();
  });
});
