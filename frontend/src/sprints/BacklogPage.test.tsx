import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeOverview, makeProposal, makeSprint, makeTicket, routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { BacklogPage } from "./BacklogPage";

const fetchMock = vi.fn();
const NOW = new Date(2026, 10, 22, 15);

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const BACKLOG = {
  items: [
    makeTicket({
      id: "tax",
      title: "Quarterly tax filing",
      priority: "High",
      estimate_minutes: 240,
    }),
    makeTicket({ id: "api", title: "Backlog API", estimate_minutes: 480, parent_title: "Sprints" }),
    makeTicket({ id: "slow", title: "Investigate slow stats" }),
  ],
  total_hours: 12,
  unestimated_count: 1,
};

function requests(method: string, path: string) {
  return fetchMock.mock.calls.filter(
    ([input, init]) =>
      new URL(String(input), "http://x").pathname === path &&
      ((init as RequestInit | undefined)?.method ?? "GET") === method,
  );
}

describe("BacklogPage", () => {
  it("shows the ranked backlog and the planned sprint against its forecast", async () => {
    const planned = makeSprint();
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/backlog": BACKLOG,
        "GET /api/v1/sprints/overview": makeOverview({ planned }),
        "GET /api/v1/sprints/s15/tickets": {
          items: [
            makeTicket({
              id: "c1",
              title: "Empty states",
              estimate_minutes: 240,
              is_carried_over: true,
            }),
            makeTicket({ id: "p1", title: "Passport", estimate_minutes: 60 }),
          ],
        },
        "GET /api/v1/sprints/s15/proposals/pending": makeProposal(),
      }),
    );

    renderWithProviders(<BacklogPage now={NOW} />);

    expect(await screen.findByText("Quarterly tax filing")).toBeVisible();
    expect(
      screen.getByText("3 tickets waiting · 12 h estimated · ranked top to bottom"),
    ).toBeVisible();
    expect(screen.getByText("↳ Sprints")).toBeVisible();
    expect(screen.getByText("1 without an estimate")).toBeVisible();
    expect(await screen.findByText("Empty states")).toBeVisible();
    expect(screen.getByText("Carried from the last sprint")).toBeVisible();
    expect(screen.getByText("Committed 5 h")).toBeVisible();
    expect(screen.getByText("10 h of slack left.")).toBeVisible();
    expect(screen.getByText(/ChatGPT sent a plan for Sprint 15/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Start Sprint 15" })).toBeEnabled();
  });

  it("pulls a ticket into the sprint and reorders", async () => {
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/backlog": BACKLOG,
        "GET /api/v1/sprints/overview": makeOverview({ planned: makeSprint() }),
        "GET /api/v1/sprints/s15/tickets": { items: [] },
        "GET /api/v1/sprints/s15/proposals/pending": null,
        "PUT /api/v1/sprints/s15/tickets/api": undefined,
        "PUT /api/v1/backlog/order": undefined,
      }),
    );
    renderWithProviders(<BacklogPage now={NOW} />);
    await screen.findByText("Backlog API");

    await userEvent.click(screen.getByRole("button", { name: "Pull Backlog API into Sprint 15" }));
    await waitFor(() => expect(requests("PUT", "/api/v1/sprints/s15/tickets/api")).toHaveLength(1));

    await userEvent.click(
      screen.getByRole("button", { name: "Move Investigate slow stats to the top" }),
    );
    await waitFor(() => expect(requests("PUT", "/api/v1/backlog/order")).toHaveLength(1));
    const [, init] = requests("PUT", "/api/v1/backlog/order")[0] ?? [];
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({
      ticket_ids: ["slow", "tax", "api"],
    });
  });

  it("offers to plan the next sprint after the active one", async () => {
    const active = makeSprint({
      id: "s14",
      number: 14,
      status: "Active",
      start_at: new Date(2026, 10, 16).toISOString(),
      end_at: new Date(2026, 10, 23).toISOString(),
    });
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/backlog": BACKLOG,
        "GET /api/v1/sprints/overview": makeOverview({ active, history: [active] }),
        "POST /api/v1/sprints": makeSprint(),
        "PUT /api/v1/sprints/s14/tickets/tax": undefined,
      }),
    );
    renderWithProviders(<BacklogPage now={NOW} />);

    await userEvent.click(await screen.findByRole("button", { name: "Plan Sprint 15" }));

    await waitFor(() => expect(requests("POST", "/api/v1/sprints")).toHaveLength(1));
    const [, init] = requests("POST", "/api/v1/sprints")[0] ?? [];
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({
      start_at: new Date(2026, 10, 23).toISOString(),
    });
  });

  it("pulls a ticket into the active sprint when none is planned", async () => {
    const active = makeSprint({ id: "s14", number: 14, status: "Active" });
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/backlog": BACKLOG,
        "GET /api/v1/sprints/overview": makeOverview({ active, history: [active] }),
        "PUT /api/v1/sprints/s14/tickets/tax": undefined,
      }),
    );
    renderWithProviders(<BacklogPage now={NOW} />);

    const pull = await screen.findByRole("button", {
      name: "Pull Quarterly tax filing into Sprint 14",
    });
    expect(pull).toHaveTextContent("Pull →");
    await userEvent.click(pull);

    await waitFor(() => expect(requests("PUT", "/api/v1/sprints/s14/tickets/tax")).toHaveLength(1));
  });

  it("offers both sprints when one is active and the next is planned", async () => {
    const active = makeSprint({ id: "s14", number: 14, status: "Active" });
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/backlog": BACKLOG,
        "GET /api/v1/sprints/overview": makeOverview({
          active,
          planned: makeSprint(),
          history: [active],
        }),
        "GET /api/v1/sprints/s15/tickets": { items: [] },
        "GET /api/v1/sprints/s15/proposals/pending": null,
      }),
    );
    renderWithProviders(<BacklogPage now={NOW} />);

    expect(
      await screen.findByRole("button", { name: "Pull Backlog API into Sprint 14" }),
    ).toHaveTextContent("Now →");
    expect(
      screen.getByRole("button", { name: "Pull Backlog API into Sprint 15" }),
    ).toHaveTextContent("Next →");
  });
});
