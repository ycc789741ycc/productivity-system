import type { BacklogTicket, Forecast, Proposal, Sprint, SprintOverview } from "../sprints/types";

export function makeSprint(overrides: Partial<Sprint> = {}): Sprint {
  return {
    id: "s15",
    number: 15,
    goal: null,
    status: "Planned",
    start_at: new Date(2026, 10, 23).toISOString(),
    end_at: new Date(2026, 10, 30).toISOString(),
    forecast_hours: null,
    committed_hours: null,
    done_hours: null,
    capacity_adjustment_hours: null,
    capacity_adjustment_note: null,
    started_at: null,
    closed_at: null,
    ticket_count: 0,
    open_ticket_count: 0,
    unestimated_count: 0,
    scope_hours: 0,
    done_now_hours: 0,
    ...overrides,
  };
}

export function makeTicket(overrides: Partial<BacklogTicket> = {}): BacklogTicket {
  return {
    id: "t1",
    title: "Ticket",
    description: null,
    status: "Open",
    priority: "Medium",
    parent_id: null,
    start_at: "2026-11-20T09:00:00Z",
    due_at: null,
    created_at: "2026-11-20T09:00:00Z",
    updated_at: "2026-11-20T09:00:00Z",
    resolved_at: null,
    archived_at: null,
    estimate_minutes: null,
    sprint_id: null,
    rank: 1,
    comment_count: 0,
    parent_title: null,
    is_carried_over: false,
    ...overrides,
  };
}

export function makeForecast(overrides: Partial<Forecast> = {}): Forecast {
  return {
    sprint_weeks: 1,
    basis: "history",
    closed_sprint_count: 3,
    velocity_hours: 15,
    low_hours: 13,
    high_hours: 16,
    adjustment_hours: 0,
    forecast_hours: 15,
    ...overrides,
  };
}

export function makeOverview(overrides: Partial<SprintOverview> = {}): SprintOverview {
  return {
    active: null,
    planned: null,
    sprint_length_weeks: 1,
    weekly_capacity_hours: 16,
    forecast: makeForecast(),
    history: [],
    ...overrides,
  };
}

export function makeProposal(overrides: Partial<Proposal> = {}): Proposal {
  return {
    id: "p1",
    sprint_id: "s15",
    status: "Pending",
    summary: null,
    capacity_adjustment_hours: null,
    capacity_adjustment_note: null,
    entries: [],
    created_at: "2026-11-22T09:14:00Z",
    resolved_at: null,
    ...overrides,
  };
}

type Route = (init: RequestInit | undefined, url: URL) => unknown;

/** A fetch stub answering by "METHOD /path"; unknown requests fail the test. */
export function routeFetch(routes: Record<string, Route | unknown>) {
  return async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://x");
    const key = `${init?.method ?? "GET"} ${url.pathname}`;
    if (!(key in routes)) throw new Error(`Unexpected request: ${key}`);
    const route = routes[key];
    const body = typeof route === "function" ? (route as Route)(init, url) : route;
    if (body === undefined) return new Response(null, { status: 204 });
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };
}
