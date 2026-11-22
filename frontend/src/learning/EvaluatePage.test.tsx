import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeAnswer, makeEvaluation } from "../test/learning";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { EvaluatePage } from "./EvaluatePage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const SCORED = makeEvaluation({
  state: "scored_by_chatgpt",
  grader: "ChatGPT",
  answer: makeAnswer({
    id: "ans-gpt",
    rubric_ticks: [true, true, true, false],
    chatgpt_ticks: [true, true, true, false],
    evaluated_by: "ChatGPT",
    feedback: "Missing how to measure with EXPLAIN.",
    points: 3,
  }),
});

describe("EvaluatePage", () => {
  it("scores a self-review answer by its ticks", async () => {
    let sent: unknown = null;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-evaluations": { items: [makeEvaluation()] },
        "POST /api/v1/learning-answers/ans1/self-evaluation": (init: RequestInit | undefined) => {
          sent = JSON.parse(String(init?.body));
          return {};
        },
      }),
    );
    renderWithProviders(<EvaluatePage />);

    expect(await screen.findByLabelText("Score 0 of 4")).toBeVisible();
    await userEvent.click(screen.getByRole("checkbox", { name: "Read pattern" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Write cost" }));

    expect(screen.getByLabelText("Score 2 of 4")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Save score · 2/4" }));
    expect(sent).toEqual({ rubric_ticks: [true, true, false, false] });
  });

  it("keeps an answer queued for ChatGPT read-only until it is switched", async () => {
    let switched = false;
    const queued = makeEvaluation({ grader: "ChatGPT" });
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-evaluations": () => ({
          items: [switched ? { ...queued, grader: "Self" } : queued],
        }),
        "POST /api/v1/learning-attempts/a2/self-review": () => {
          switched = true;
          return {};
        },
      }),
    );
    renderWithProviders(<EvaluatePage />);

    const preview = await screen.findByRole("region", { name: "Queued for ChatGPT" });
    expect(within(preview).getByText("Read pattern")).toBeVisible();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("button", { name: /Save score/ })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Review it myself instead" }));

    expect(switched).toBe(true);
    expect(await screen.findByRole("checkbox", { name: "Read pattern" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Save score · 0/4" })).toBeVisible();
  });

  it("locks ChatGPT's ticks and confirms its score", async () => {
    let confirmed = false;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-evaluations": { items: [SCORED] },
        "POST /api/v1/learning-answers/ans-gpt/confirm": () => {
          confirmed = true;
          return {};
        },
      }),
    );
    renderWithProviders(<EvaluatePage />);

    const locked = await screen.findByRole("region", { name: "ChatGPT's evaluation" });
    const missed = within(locked).getByText(", not met");
    expect(missed.closest("li")).toHaveTextContent("EXPLAIN");
    expect(within(locked).getAllByText(", met")).toHaveLength(3);
    expect(within(locked).queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getByLabelText("Score 3 of 4")).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Confirm 3/4" }));
    expect(confirmed).toBe(true);
  });

  it("needs changed ticks and a reason to override ChatGPT", async () => {
    let sent: unknown = null;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/learning-evaluations": { items: [SCORED] },
        "POST /api/v1/learning-answers/ans-gpt/override": (init: RequestInit | undefined) => {
          sent = JSON.parse(String(init?.body));
          return {};
        },
      }),
    );
    renderWithProviders(<EvaluatePage />);

    await userEvent.click(await screen.findByRole("button", { name: "Override" }));
    const save = screen.getByRole("button", { name: "Save override · 3/4" });
    expect(save).toBeDisabled();
    expect(screen.getByText("Change at least one tick to override.")).toBeVisible();
    // ChatGPT's locked block stays visible above the user's own ticks.
    expect(screen.getByRole("region", { name: "ChatGPT's evaluation" })).toBeVisible();

    await userEvent.click(screen.getByRole("checkbox", { name: "EXPLAIN" }));
    expect(screen.getByText("Add a reason to save the override.")).toBeVisible();
    await userEvent.type(
      screen.getByRole("textbox", { name: /Why do you disagree/ }),
      "It does mention EXPLAIN",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save override · 4/4" }));

    expect(sent).toEqual({
      rubric_ticks: [true, true, true, true],
      reason: "It does mention EXPLAIN",
    });
  });
});
