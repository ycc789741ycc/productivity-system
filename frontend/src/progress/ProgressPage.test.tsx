import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeTicketStats } from "../test/ticketStats";
import { renderWithProviders } from "../test/utils";
import { ProgressPage } from "./ProgressPage";
import type { TicketStats } from "./types";

const fetchMock = vi.fn();
// Saturday Nov 21 2026, local time.
const NOW = new Date(2026, 10, 21, 15);

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function serve(stats: TicketStats) {
  fetchMock.mockImplementation(async () => {
    return new Response(JSON.stringify(stats), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });
}

/** The `call`-th request for stats; the page also asks for the sprint overview. */
function requestedPeriod(call: number): { start: string | null; end: string | null } {
  const urls = fetchMock.mock.calls
    .map((args) => new URL(args[0] as string, "http://x"))
    .filter((url) => url.pathname === "/api/v1/tickets/stats");
  const url = urls[call];
  return {
    start: url?.searchParams.get("start") ?? null,
    end: url?.searchParams.get("end") ?? null,
  };
}

const BUSY_WEEK = makeTicketStats({
  weekly_capacity_hours: 40,
  period_capacity_hours: 40,
  velocity_hours: 30,
  current: {
    done_count: 12,
    failed_count: 2,
    done_hours: 36,
    failed_hours: 5,
    completion_rate: 12 / 14,
    due_count: 9,
    on_time_count: 7,
    median_cycle_hours: 43,
  },
  previous: {
    done_count: 9,
    failed_count: 0,
    done_hours: 28,
    failed_hours: 0,
    completion_rate: 1,
    due_count: 5,
    on_time_count: 5,
    median_cycle_hours: 50,
  },
  plan: {
    planned_count: 15,
    planned_hours: 45,
    estimated_count: 13,
    done_count: 12,
    done_hours: 32,
    failed_count: 2,
    failed_hours: 5,
    carried_count: 1,
    carried_hours: 8,
    unplanned_done_count: 2,
    unplanned_done_hours: 4,
  },
  attention: [
    {
      ticket_id: "t1",
      title: "Draft Q1 budget",
      status: "Doing",
      priority: "High",
      estimate_minutes: 480,
      reason: "overdue",
      since: new Date(2026, 10, 19).toISOString(),
    },
  ],
  goals: [
    {
      ticket_id: "g1",
      title: "Home renovation",
      children_count: 8,
      children_done_count: 5,
      children_hours: 34,
      children_done_hours: 21,
      done_in_period_count: 2,
    },
  ],
});

describe("ProgressPage", () => {
  it("asks for this week, Monday to Monday", async () => {
    serve(makeTicketStats());
    renderWithProviders(<ProgressPage now={NOW} />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(requestedPeriod(0)).toEqual({
      start: new Date(2026, 10, 16).toISOString(),
      end: new Date(2026, 10, 23).toISOString(),
    });
  });

  it("shows an empty state for a quiet week", async () => {
    serve(makeTicketStats());
    renderWithProviders(<ProgressPage now={NOW} />);
    expect(await screen.findByRole("heading", { name: "Nothing in this week" })).toBeVisible();
  });

  it("shows ticket counts, then hours against capacity", async () => {
    serve(BUSY_WEEK);
    renderWithProviders(<ProgressPage now={NOW} />);

    expect(await screen.findByText("+3 vs 9 the period before")).toBeVisible();
    expect(screen.getByText("86%")).toBeVisible();
    expect(screen.getByText("7 of 9 with a due date")).toBeVisible();
    expect(screen.getByRole("link", { name: /Draft Q1 budget/ })).toHaveAttribute(
      "href",
      "/tickets/t1",
    );

    await userEvent.click(screen.getByRole("button", { name: "Hours" }));

    expect(screen.getByText("113%")).toBeVisible();
    expect(screen.getByText("45 h planned · 40 h capacity")).toBeVisible();
    expect(screen.getByText("5 h over capacity")).toBeVisible();
    expect(screen.getByText("2 planned tickets have no estimate")).toBeVisible();
    expect(screen.getByRole("heading", { name: /Velocity/ })).toBeVisible();
    expect(screen.getByText(/below your 40 h capacity/)).toBeVisible();
    expect(screen.getByText("21 h / 34 h · +2 this period")).toBeVisible();
  });

  it("steps back a week and switches to months", async () => {
    serve(BUSY_WEEK);
    renderWithProviders(<ProgressPage now={NOW} />);
    await screen.findByText("+3 vs 9 the period before");

    await userEvent.click(screen.getByRole("button", { name: "Previous week" }));
    await waitFor(() => expect(requestedPeriod(1).start).not.toBeNull());
    expect(requestedPeriod(1).start).toBe(new Date(2026, 10, 9).toISOString());
    expect(screen.getByText(/Last week/)).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Month" }));
    await waitFor(() => expect(requestedPeriod(2).start).not.toBeNull());
    expect(requestedPeriod(2)).toEqual({
      start: new Date(2026, 10, 1).toISOString(),
      end: new Date(2026, 11, 1).toISOString(),
    });
  });
});
