import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { KanbanBoard } from "./KanbanBoard";
import type { Ticket } from "./types";
import { renderWithProviders } from "../test/utils";

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

function ticket(overrides: Partial<Ticket> & Pick<Ticket, "id" | "title" | "status">): Ticket {
  return {
    description: null,
    priority: "Medium",
    parent_id: null,
    start_at: "2026-05-01T00:00:00Z",
    due_at: null,
    created_at: "2026-05-01T00:00:00Z",
    updated_at: "2026-05-01T00:00:00Z",
    resolved_at: null,
    archived_at: null,
    estimate_minutes: null,
    sprint_id: null,
    rank: 0,
    comment_count: 0,
    ...overrides,
  };
}

describe("KanbanBoard", () => {
  it("groups tickets into the four lifecycle columns", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        items: [
          ticket({ id: "1", title: "open-1", status: "Open" }),
          ticket({ id: "2", title: "open-2", status: "Open" }),
          ticket({ id: "3", title: "doing-1", status: "Doing" }),
          ticket({
            id: "4",
            title: "done-1",
            status: "Done",
            resolved_at: "2026-05-02T00:00:00Z",
          }),
        ],
        next_cursor: null,
      }),
    );

    renderWithProviders(<KanbanBoard query={{}} />);

    const open = await screen.findByRole("region", { name: /Open \(2\)/ });
    expect(within(open).getByText("open-1")).toBeInTheDocument();
    expect(within(open).getByText("open-2")).toBeInTheDocument();

    const doing = screen.getByRole("region", { name: /Doing \(1\)/ });
    expect(within(doing).getByText("doing-1")).toBeInTheDocument();

    const done = screen.getByRole("region", { name: /Done \(1\)/ });
    expect(within(done).getByText("done-1")).toBeInTheDocument();

    const failed = screen.getByRole("region", { name: /Failed \(0\)/ });
    expect(within(failed).getByText(/No tickets/i)).toBeInTheDocument();
  });

  it("forwards the priority filter as a query param", async () => {
    fetchMock.mockResolvedValue(jsonResponse({ items: [], next_cursor: null }));

    renderWithProviders(<KanbanBoard query={{ priority: "High" }} />);

    await screen.findByRole("region", { name: /Open \(0\)/ });

    const url = fetchMock.mock.calls[0]![0] as string;
    expect(url).toContain("priority=High");
    expect(url).toContain("limit=100");
  });
  it("says when more tickets exist than the board shows", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        items: [ticket({ id: "1", title: "only", status: "Open" })],
        next_cursor: null,
        total: 150,
      }),
    );
    renderWithProviders(<KanbanBoard query={{ sort: "due" }} />);
    expect(await screen.findByText(/100 most urgent tickets/)).toBeInTheDocument();
  });

  it("keeps the newest-first wording without a sort", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse({
        items: [ticket({ id: "1", title: "only", status: "Open" })],
        next_cursor: "abc",
        total: 150,
      }),
    );
    renderWithProviders(<KanbanBoard query={{}} />);
    expect(await screen.findByText(/100 most recent tickets/)).toBeInTheDocument();
  });
});
