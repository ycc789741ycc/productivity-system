import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeOverview, makeSprint, makeTicket, routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { SprintPage } from "./SprintPage";

const fetchMock = vi.fn();
const NOW = new Date(2026, 10, 22, 15);

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const ACTIVE = makeSprint({
  id: "s14",
  number: 14,
  status: "Active",
  goal: "Polish Progress",
  start_at: new Date(2026, 10, 16).toISOString(),
  end_at: new Date(2026, 10, 23).toISOString(),
  committed_hours: 13,
  forecast_hours: 15,
  ticket_count: 3,
  scope_hours: 15,
  done_now_hours: 9,
});

describe("SprintPage", () => {
  it("shows the active sprint and closes it, carrying unfinished work", async () => {
    let closed = false;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/sprints/overview": makeOverview({ active: ACTIVE, history: [ACTIVE] }),
        "GET /api/v1/sprints/s14/tickets": {
          items: [
            makeTicket({ id: "a", title: "Empty states", status: "Doing", estimate_minutes: 240 }),
            makeTicket({ id: "b", title: "Safari overflow", estimate_minutes: 120 }),
            makeTicket({
              id: "c",
              title: "Capacity setting",
              status: "Done",
              estimate_minutes: 480,
              resolved_at: new Date(2026, 10, 18).toISOString(),
            }),
          ],
        },
        "POST /api/v1/sprints/s14/close": () => {
          closed = true;
          return { closed: ACTIVE, next: makeSprint(), moved_ticket_count: 2 };
        },
      }),
    );
    renderWithProviders(<SprintPage now={NOW} />);

    expect(await screen.findByRole("heading", { name: "Sprint 14" })).toBeVisible();
    expect(screen.getByText("Last day")).toBeVisible();
    expect(screen.getByText("Polish Progress")).toBeVisible();
    expect(
      await screen.findByText(/2 unfinished tickets \(6 h\) move straight into the next sprint/),
    ).toBeVisible();
    expect(screen.getByText("+ 2 h added since the start · forecast 15 h")).toBeVisible();
    expect(screen.getByText("60%")).toBeVisible();
    expect(screen.getByRole("img", { name: /Burndown/ })).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Close and plan the next sprint" }));
    await waitFor(() => expect(closed).toBe(true));
  });

  it("points to the backlog when no sprint runs", async () => {
    fetchMock.mockImplementation(
      routeFetch({ "GET /api/v1/sprints/overview": makeOverview({ planned: makeSprint() }) }),
    );
    renderWithProviders(<SprintPage now={NOW} />);

    expect(await screen.findByText("No sprint running")).toBeVisible();
    expect(screen.getByRole("link", { name: "Go to the backlog" })).toHaveAttribute(
      "href",
      "/backlog",
    );
  });
});
