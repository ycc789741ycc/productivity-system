import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { GanttChart } from "./GanttChart";
import type { Ticket } from "./types";

function ticket(o: Partial<Ticket> & Pick<Ticket, "id" | "title">): Ticket {
  return {
    description: null,
    status: "Open",
    priority: "Medium",
    parent_id: null,
    start_at: "2026-05-01T00:00:00Z",
    due_at: "2026-05-08T00:00:00Z",
    created_at: "2026-05-01T00:00:00Z",
    updated_at: "2026-05-01T00:00:00Z",
    resolved_at: null,
    archived_at: null,
    estimate_minutes: null,
    sprint_id: null,
    rank: 0,
    comment_count: 0,
    ...o,
  };
}

function renderInRouter(ui: React.ReactElement) {
  return render(<MemoryRouter>{ui}</MemoryRouter>);
}

describe("GanttChart", () => {
  it("renders a placeholder when there are no tickets", () => {
    renderInRouter(<GanttChart tickets={[]} />);
    expect(screen.getByText(/No tickets to display/i)).toBeInTheDocument();
  });

  it("renders a row label per ticket and links to its detail page", () => {
    renderInRouter(
      <GanttChart
        tickets={[
          ticket({ id: "1", title: "Parent task" }),
          ticket({ id: "2", title: "Child task", parent_id: "1" }),
        ]}
      />,
    );

    const parent = screen.getByRole("link", { name: "Parent task" });
    expect(parent).toHaveAttribute("href", "/tickets/1");
    const child = screen.getByRole("link", { name: "Child task" });
    expect(child).toHaveAttribute("href", "/tickets/2");
  });

  it("orders children directly below their parent", () => {
    renderInRouter(
      <GanttChart
        tickets={[
          ticket({ id: "c", title: "Child", parent_id: "p" }),
          ticket({ id: "p", title: "Parent" }),
          ticket({ id: "r", title: "Other root" }),
        ]}
      />,
    );

    const links = screen.getAllByRole("link").map((el) => el.textContent);
    const parentIdx = links.indexOf("Parent");
    const childIdx = links.indexOf("Child");
    expect(parentIdx).toBeGreaterThanOrEqual(0);
    expect(childIdx).toBe(parentIdx + 1);
  });
});
