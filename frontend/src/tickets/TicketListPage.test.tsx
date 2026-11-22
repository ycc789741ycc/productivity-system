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

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("localStorage", storageStub);
  fetchMock.mockImplementation(
    async () =>
      new Response(JSON.stringify({ items: [], next_cursor: null, total: 0 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
  );
  stored.clear();
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function requestedSorts(): (string | null)[] {
  return fetchMock.mock.calls
    .map((args) => new URL(args[0] as string, "http://x"))
    .filter((url) => url.pathname === "/api/v1/tickets")
    .map((url) => url.searchParams.get("sort"));
}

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
