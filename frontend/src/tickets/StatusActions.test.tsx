import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusActions } from "./StatusActions";
import type { Ticket } from "./types";
import { renderWithProviders } from "../test/utils";

function ticket(status: Ticket["status"]): Ticket {
  return {
    id: "t1",
    title: "Ticket",
    description: null,
    status,
    priority: "Medium",
    parent_id: null,
    start_at: "2026-05-01T00:00:00Z",
    due_at: null,
    created_at: "2026-05-01T00:00:00Z",
    updated_at: "2026-05-01T00:00:00Z",
    resolved_at: status === "Done" || status === "Failed" ? "2026-05-02T00:00:00Z" : null,
    archived_at: null,
    estimate_minutes: null,
    sprint_id: null,
    rank: 0,
    comment_count: 0,
  };
}

function buttonNames(): string[] {
  return screen.getAllByRole("button").map((b) => b.textContent ?? "");
}

describe("StatusActions", () => {
  it("offers only the lifecycle moves allowed from Doing", () => {
    renderWithProviders(<StatusActions ticket={ticket("Doing")} />);
    expect(buttonNames()).toEqual(["Back to Open", "Mark done", "Mark failed"]);
  });

  it("offers Start and Mark failed from Open", () => {
    renderWithProviders(<StatusActions ticket={ticket("Open")} />);
    expect(buttonNames()).toEqual(["Start", "Mark failed"]);
  });

  it("offers only Reopen from a terminal status", () => {
    renderWithProviders(<StatusActions ticket={ticket("Failed")} />);
    expect(buttonNames()).toEqual(["Reopen"]);
  });
});
