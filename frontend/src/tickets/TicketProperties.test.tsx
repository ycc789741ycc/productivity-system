import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { TicketProperties } from "./TicketProperties";
import type { Ticket } from "./types";

const fetchMock = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const ticket: Ticket = {
  id: "t1",
  title: "Migrate tokens",
  description: null,
  status: "Doing",
  priority: "Medium",
  parent_id: null,
  start_at: "2026-11-18T00:00:00Z",
  due_at: "2020-01-01T00:00:00Z",
  created_at: "2026-11-18T00:00:00Z",
  updated_at: "2026-11-18T00:00:00Z",
  resolved_at: null,
  archived_at: null,
  estimate_minutes: null,
  sprint_id: null,
  rank: 0,
  comment_count: 0,
};

const parent: Ticket = { ...ticket, id: "p1", title: "Flashcard v2", due_at: null };

function lastPatchBody(): unknown {
  const patches = fetchMock.mock.calls.filter(
    (call: unknown[]) => (call[1] as RequestInit | undefined)?.method === "PATCH",
  );
  const last = patches[patches.length - 1];
  return last ? JSON.parse((last[1] as RequestInit).body as string) : undefined;
}

describe("TicketProperties", () => {
  it("saves priority and parent as soon as they change", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(ticket), { headers: { "content-type": "application/json" } }),
    );
    renderWithProviders(<TicketProperties ticket={ticket} parentCandidates={[ticket, parent]} />);

    await userEvent.selectOptions(screen.getByLabelText("Priority"), "High");
    await waitFor(() => expect(lastPatchBody()).toEqual({ priority: "High" }));

    const parentSelect = screen.getByLabelText("Parent");
    // The ticket itself is never offered as its own parent.
    expect(screen.queryByRole("option", { name: ticket.title })).toBeNull();
    await userEvent.selectOptions(parentSelect, "p1");
    await waitFor(() => expect(lastPatchBody()).toEqual({ parent_id: "p1" }));
  });

  it("flags an unresolved ticket past its due date", () => {
    renderWithProviders(<TicketProperties ticket={ticket} parentCandidates={[]} />);
    expect(screen.getByText("Due · overdue")).toBeInTheDocument();
  });
});
