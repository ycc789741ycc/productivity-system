import { screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeForecast, makeOverview, makeSprint, routeFetch } from "../test/sprints";
import { makeTicketStats } from "../test/ticketStats";
import { renderWithProviders } from "../test/utils";
import { ProgressPage } from "./ProgressPage";

const fetchMock = vi.fn();
const NOW = new Date(2026, 10, 22, 15);

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const CLOSED = makeSprint({ id: "s13", number: 13, status: "Closed", done_hours: 14 });
const ACTIVE = makeSprint({
  id: "s14",
  number: 14,
  status: "Active",
  start_at: new Date(2026, 10, 16).toISOString(),
  end_at: new Date(2026, 10, 23).toISOString(),
  done_now_hours: 9,
});

describe("ProgressPage, Sprint period", () => {
  it("asks for the active sprint's stats by its id and shows sprint velocity", async () => {
    const statsUrls: URL[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/sprints/overview": makeOverview({
          active: ACTIVE,
          history: [CLOSED, ACTIVE],
          forecast: makeForecast({ velocity_hours: 15, forecast_hours: 15 }),
        }),
        "GET /api/v1/tickets/stats": (_init: RequestInit | undefined, url: URL) => {
          statsUrls.push(url);
          return makeTicketStats({
            plan: { ...makeTicketStats().plan, planned_count: 3, planned_hours: 15 },
          });
        },
      }),
    );

    renderWithProviders(<ProgressPage now={NOW} />, {
      initialEntries: ["/progress?period=sprint"],
    });

    expect(await screen.findByRole("heading", { name: "Velocity · last 2 sprints" })).toBeVisible();
    expect(screen.getByText(/This sprint · Sprint 14/)).toBeVisible();
    expect(screen.getByRole("heading", { name: "Next sprint forecast" })).toBeVisible();
    await waitFor(() => expect(statsUrls.length).toBeGreaterThan(0));
    const url = statsUrls.at(-1);
    expect(url?.searchParams.get("sprint_id")).toBe("s14");
    expect(url?.searchParams.get("start")).toBe(ACTIVE.start_at);
    expect(screen.getByRole("button", { name: "Next sprint" })).toBeDisabled();
  });

  it("says there are no sprints yet", async () => {
    fetchMock.mockImplementation(routeFetch({ "GET /api/v1/sprints/overview": makeOverview() }));
    renderWithProviders(<ProgressPage now={NOW} />, {
      initialEntries: ["/progress?period=sprint"],
    });

    expect(await screen.findByText("No sprints yet")).toBeVisible();
  });
});
