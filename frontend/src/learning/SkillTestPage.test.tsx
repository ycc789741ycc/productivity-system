import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeTest } from "../test/learning";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { SkillTestPage } from "./SkillTestPage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function renderTest() {
  return renderWithProviders(
    <Routes>
      <Route path="/learn/skills/:id/test" element={<SkillTestPage />} />
      <Route path="/learn/goals/:id" element={<p>Goal page</p>} />
    </Routes>,
    { initialEntries: ["/learn/skills/backend/test"] },
  );
}

describe("SkillTestPage", () => {
  it("submits every answer with the chosen grader", async () => {
    let sent: unknown = null;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-skills/backend/test": makeTest(),
        "POST /api/v1/learning-skills/backend/attempts": (init: RequestInit | undefined) => {
          sent = JSON.parse(String(init?.body));
          return { status: "Awaiting evaluation", grader: "Self", points: 2, max_points: 6 };
        },
      }),
    );
    renderTest();

    const submit = await screen.findByRole("button", { name: "Submit test" });
    expect(submit).toBeDisabled();
    expect(screen.getByText("3 questions left to answer.")).toBeVisible();

    await userEvent.click(screen.getByRole("radio", { name: "404" }));
    await userEvent.click(screen.getByRole("radio", { name: "HttpOnly cookie" }));
    await userEvent.type(screen.getByLabelText("Your answer"), "POST and GET scoped by owner");
    await userEvent.click(screen.getByRole("radio", { name: /Me \(self-review\)/ }));
    expect(screen.getByText("Scored on: Resources · Auth · Ownership · Errors")).toBeVisible();
    await userEvent.click(submit);

    expect(await screen.findByText("Goal page")).toBeVisible();
    expect(sent).toEqual({
      grader: "Self",
      answers: [
        { question_id: "q1", chosen_option_index: 1 },
        { question_id: "q2", chosen_option_index: 1 },
        { question_id: "q3", text: "POST and GET scoped by owner" },
      ],
    });
  });

  it("refuses a locked skill", async () => {
    fetchMock.mockImplementation(
      routeFetch({ "GET /api/v1/learning-skills/backend/test": makeTest({ status: "Locked" }) }),
    );
    renderTest();

    expect(await screen.findByText(/This skill is locked/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Submit test" })).toBeNull();
  });

  it("names the material a question draws on", async () => {
    const test = makeTest();
    test.questions[2]!.citation = {
      material_id: "m1",
      material_title: "REST design",
      section: "resources",
      section_title: "Resources",
      excerpt: null,
    };
    fetchMock.mockImplementation(routeFetch({ "GET /api/v1/learning-skills/backend/test": test }));
    renderTest();

    expect(await screen.findByRole("link", { name: "REST design § Resources" })).toHaveAttribute(
      "href",
      "/knowledge/m1#resources",
    );
    expect(screen.getByText(/Draws on/)).toBeVisible();
  });
});
