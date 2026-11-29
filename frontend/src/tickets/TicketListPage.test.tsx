import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { TicketListPage } from "./TicketListPage";

const fetchMock = vi.fn();
const stored = new Map<string, string>();
const storageStub = {
  getItem: (key: string) => stored.get(key) ?? null,
  setItem: (key: string, value: string) => void stored.set(key, value),
  removeItem: (key: string) => void stored.delete(key),
  clear: () => stored.clear(),
};

const ACTIVE_SPRINT = { id: "sprint-7", number: 7, status: "Active" };
let activeSprint: typeof ACTIVE_SPRINT | null = ACTIVE_SPRINT;

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("localStorage", storageStub);
  activeSprint = ACTIVE_SPRINT;
  fetchMock.mockImplementation(async (input: string) =>
    new URL(input, "http://x").pathname === "/api/v1/sprints/overview"
      ? json({ active: activeSprint, planned: null })
      : json({ items: [], next_cursor: null, total: 0 }),
  );
  stored.clear();
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function ticketListUrls(): URL[] {
  return fetchMock.mock.calls
    .map((args) => new URL(args[0] as string, "http://x"))
    .filter((url) => url.pathname === "/api/v1/tickets");
}

function requestedSorts(): (string | null)[] {
  return ticketListUrls().map((url) => url.searchParams.get("sort"));
}

describe("TicketListPage board sprint", () => {
  it("shows only the active sprint's tickets, past the archive cutoff", async () => {
    renderWithProviders(<TicketListPage view="board" />);
    await waitFor(() => expect(ticketListUrls().length).toBeGreaterThan(0));
    for (const url of ticketListUrls()) {
      expect(url.searchParams.get("sprint_id")).toBe("sprint-7");
      expect(url.searchParams.get("archived")).toBe("all");
    }
    expect(await screen.findByText(/^Sprint 7 · 0 tickets/)).toBeInTheDocument();
  });

  it("asks to plan a sprint when none is active, without listing tickets", async () => {
    activeSprint = null;
    renderWithProviders(<TicketListPage view="board" />);
    expect(await screen.findByText(/No sprint is active/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Plan a sprint/ })).toHaveAttribute("href", "/backlog");
    expect(ticketListUrls()).toEqual([]);
  });

  it("leaves the timeline unscoped", async () => {
    renderWithProviders(<TicketListPage view="timeline" />);
    await waitFor(() => expect(ticketListUrls().length).toBeGreaterThan(0));
    expect(ticketListUrls().every((url) => !url.searchParams.has("sprint_id"))).toBe(true);
  });
});

describe("TicketListPage board sort", () => {
  it("lists newest first by default", async () => {
    renderWithProviders(<TicketListPage view="board" />);
    await waitFor(() => expect(requestedSorts().length).toBeGreaterThan(0));
    expect(requestedSorts().every((s) => s === null)).toBe(true);
    expect(screen.getByRole("button", { name: "Newest" })).toHaveAttribute("aria-pressed", "true");
  });

  it("asks the server for due-date order and remembers the choice", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TicketListPage view="board" />);

    await user.click(screen.getByRole("button", { name: "Due date" }));

    await waitFor(() => expect(requestedSorts()).toContain("due"));
    expect(screen.getByRole("button", { name: "Due date" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(stored.get("board-sort")).toBe("due");
  });

  it("reads the order from the URL", async () => {
    renderWithProviders(<TicketListPage view="board" />, { initialEntries: ["/?sort=due"] });
    await waitFor(() => expect(requestedSorts()).toContain("due"));
    expect(requestedSorts()).not.toContain(null);
  });

  it("falls back to the remembered order", async () => {
    stored.set("board-sort", "due");
    renderWithProviders(<TicketListPage view="board" />);
    await waitFor(() => expect(requestedSorts()).toContain("due"));
  });

  it("keeps the timeline in its own order", async () => {
    renderWithProviders(<TicketListPage view="timeline" />, { initialEntries: ["/?sort=due"] });
    await waitFor(() => expect(requestedSorts().length).toBeGreaterThan(0));
    expect(requestedSorts()).not.toContain("due");
    expect(screen.queryByRole("group", { name: "Sort tickets" })).toBeNull();
  });
});
