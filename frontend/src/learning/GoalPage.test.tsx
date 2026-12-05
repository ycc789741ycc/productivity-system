import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeMaterialSummary } from "../test/knowledge";
import { makeAnswer, makeGoal, makeSkill } from "../test/learning";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { GoalPage } from "./GoalPage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

// Skills without a reading list.
const NO_READING = { "GET /api/v1/materials": { items: [], total: 0 } };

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
    fetchMock.mockImplementation(
      routeFetch({ ...NO_READING, "GET /api/v1/learning-goals/g1": makeGoal() }),
    );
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
    fetchMock.mockImplementation(
      routeFetch({ ...NO_READING, "GET /api/v1/learning-goals/g1": makeGoal() }),
    );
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
        ...NO_READING,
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
        ...NO_READING,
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

  it("shows a skill's reading list and points a missed answer at what to review", async () => {
    const readCalls: string[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-goals/g1": makeGoal(),
        "GET /api/v1/materials": (_: unknown, url: URL) => {
          expect(url.searchParams.get("learning_skill_id")).toBe("programming");
          return {
            items: [
              makeMaterialSummary({ id: "m1", title: "Functions", read_state: "read" }),
              makeMaterialSummary({ id: "m2", title: "Control flow", read_state: "updated" }),
            ],
            total: 2,
          };
        },
        "PUT /api/v1/materials/m2/read": () => {
          readCalls.push("m2");
          return makeMaterialSummary({ id: "m2", read_state: "read" });
        },
        "GET /api/v1/learning-skills/programming/attempts": {
          items: [
            {
              id: "a1",
              status: "Passed",
              grader: "Self",
              points: 4,
              max_points: 6,
              created_at: "2026-11-10T09:00:00Z",
              resolved_at: "2026-11-10T10:00:00Z",
              learning_skill_id: "programming",
              skill_title: "Programming",
              answers: [
                makeAnswer({
                  points: 2,
                  evaluated_by: "Self",
                  citation: {
                    material_id: "m2",
                    material_title: "Control flow",
                    section: "loops",
                    section_title: "Loops",
                    excerpt: "A loop repeats a block.",
                  },
                }),
              ],
            },
          ],
        },
      }),
    );
    renderGoal();

    await userEvent.click(await screen.findByRole("button", { name: "Programming, Completed" }));
    expect(await screen.findByRole("heading", { name: "Reading · 1 of 2 read" })).toBeVisible();
    expect(screen.getByText("Updated")).toBeVisible();
    await userEvent.click(screen.getByRole("checkbox", { name: "Read Control flow" }));
    await vi.waitFor(() => expect(readCalls).toEqual(["m2"]));

    await userEvent.click(await screen.findByRole("button", { name: /Attempt 1/ }));
    expect(screen.getByRole("link", { name: "Control flow § Loops" })).toHaveAttribute(
      "href",
      "/knowledge/m2#loops",
    );
    expect(screen.getByText("A loop repeats a block.")).toBeInTheDocument();
  });

  it("deletes a skill after confirming", async () => {
    let deleted = false;
    const goal = makeGoal();
    fetchMock.mockImplementation(
      routeFetch({
        ...NO_READING,
        "GET /api/v1/learning-goals/g1": () =>
          deleted ? { ...goal, skills: goal.skills.filter((s) => s.id !== "backend") } : goal,
        "DELETE /api/v1/learning-skills/backend": () => {
          deleted = true;
          return { ...goal, skills: goal.skills.filter((s) => s.id !== "backend") };
        },
      }),
    );
    renderGoal();

    await userEvent.click(await screen.findByRole("button", { name: /^Backend, / }));
    await userEvent.click(screen.getByRole("button", { name: "Delete skill" }));
    expect(screen.getByText(/Skills that require it no longer do/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Delete skill" }));

    await vi.waitFor(() => expect(screen.queryByRole("button", { name: /^Backend, / })).toBeNull());
    expect(deleted).toBe(true);
  });

  it("offers to delete the goal instead of its only skill", async () => {
    const goal = makeGoal({ skills: [makeSkill()], skill_count: 1 });
    fetchMock.mockImplementation(
      routeFetch({ ...NO_READING, "GET /api/v1/learning-goals/g1": goal }),
    );
    renderGoal();

    expect(await screen.findByText(/delete the goal instead/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Delete skill" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Delete goal" }));
    expect(screen.getByText(/with its 1 skills, tests and attempts/)).toBeVisible();
  });
});
