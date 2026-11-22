import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../test/utils";
import { TicketBreadcrumb } from "./TicketBreadcrumb";
import { TicketLineage } from "./TicketLineage";
import type { Ticket, TicketAncestor } from "./types";

const base: Ticket = {
  id: "t1",
  title: "Draft changelog",
  description: null,
  status: "Doing",
  priority: "Medium",
  parent_id: "p2",
  start_at: "2026-11-18T00:00:00Z",
  due_at: null,
  created_at: "2026-11-18T00:00:00Z",
  updated_at: "2026-11-18T00:00:00Z",
  resolved_at: null,
  archived_at: null,
  estimate_minutes: null,
  sprint_id: null,
  rank: 0,
  comment_count: 0,
};

const ancestors: TicketAncestor[] = [
  { id: "p1", title: "Q4 launch", status: "Doing" },
  { id: "p2", title: "Write release notes", status: "Open" },
];

describe("TicketLineage", () => {
  it("lists ancestors root first, then this ticket, then its children", () => {
    const child: Ticket = { ...base, id: "c1", title: "Collect merged PRs", status: "Done" };
    renderWithProviders(<TicketLineage ticket={base} ancestors={ancestors} children={[child]} />);

    const rows = screen.getAllByRole("listitem");
    expect(rows.map((r) => r.textContent)).toEqual([
      "Q4 launchDoing",
      "└Write release notesOpen",
      "└Draft changelog (this ticket)Doing",
      "└Collect merged PRsDone",
    ]);
    expect(rows[2]).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Q4 launch" })).toHaveAttribute("href", "/tickets/p1");
    expect(screen.queryByRole("link", { name: /Draft changelog/ })).toBeNull();
  });

  it("renders nothing for a root ticket without children", () => {
    const { container } = renderWithProviders(
      <TicketLineage ticket={{ ...base, parent_id: null }} ancestors={[]} children={[]} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe("TicketBreadcrumb", () => {
  it("links every ancestor in order and ends on this ticket", () => {
    renderWithProviders(
      <TicketBreadcrumb title="Draft changelog" isArchived={false} ancestors={ancestors} />,
    );
    const links = screen.getAllByRole("link").map((a) => a.textContent);
    expect(links).toEqual(["Board", "Q4 launch", "Write release notes"]);
    expect(screen.getByText("Draft changelog")).toHaveAttribute("aria-current", "page");
  });

  it("offers a button to reveal folded middle ancestors", () => {
    renderWithProviders(
      <TicketBreadcrumb
        title="Leaf"
        isArchived={false}
        ancestors={[
          { id: "a", title: "A", status: "Open" },
          { id: "b", title: "B", status: "Open" },
          { id: "c", title: "C", status: "Open" },
        ]}
      />,
    );
    expect(screen.getByRole("button", { name: "Show 1 more parent tickets" })).toBeInTheDocument();
  });
});
