import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TicketCard } from "./TicketCard";
import type { Ticket } from "./types";
import { renderWithProviders } from "../test/utils";

const NOW = new Date("2026-05-10T12:00:00Z");

const ticket: Ticket = {
  id: "00000000-0000-0000-0000-000000000001",
  title: "Investigate flaky CI",
  description: "It fails maybe once a day.",
  status: "Doing",
  priority: "High",
  parent_id: null,
  start_at: "2026-05-01T00:00:00Z",
  due_at: null,
  created_at: "2026-05-01T10:00:00Z",
  updated_at: "2026-05-02T11:00:00Z",
  resolved_at: null,
  archived_at: null,
  estimate_minutes: null,
  sprint_id: null,
  rank: 0,
  comment_count: 0,
};

describe("TicketCard", () => {
  it("links to the ticket detail page and renders title, description and priority", () => {
    renderWithProviders(<TicketCard ticket={ticket} now={NOW} />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", `/tickets/${ticket.id}`);
    expect(screen.getByRole("heading", { name: ticket.title })).toBeInTheDocument();
    expect(screen.getByText(ticket.description!)).toBeInTheDocument();
    expect(screen.getByLabelText("priority High")).toBeInTheDocument();
  });

  it("shows a Markdown description as a plain-text excerpt", () => {
    renderWithProviders(
      <TicketCard
        ticket={{ ...ticket, description: "## Steps\n\n- **rerun** the job\n- check `logs`" }}
        now={NOW}
      />,
    );
    expect(screen.getByText("Steps rerun the job check logs")).toBeInTheDocument();
    expect(screen.queryByText(/\*\*|##/)).toBeNull();
  });

  it("omits the description block when there is none", () => {
    const { container } = renderWithProviders(
      <TicketCard ticket={{ ...ticket, description: null }} now={NOW} />,
    );
    expect(container.querySelector(".ticket-card-desc")).toBeNull();
  });

  it("marks an unresolved ticket past its due date as overdue", () => {
    renderWithProviders(
      <TicketCard ticket={{ ...ticket, due_at: "2026-05-08T00:00:00Z" }} now={NOW} />,
    );
    expect(screen.getByText(/Overdue/)).toBeInTheDocument();
  });

  it("does not call a resolved ticket overdue", () => {
    renderWithProviders(
      <TicketCard
        ticket={{
          ...ticket,
          status: "Done",
          due_at: "2026-05-08T00:00:00Z",
          resolved_at: "2026-05-09T00:00:00Z",
        }}
        now={NOW}
      />,
    );
    expect(screen.queryByText(/Overdue/)).toBeNull();
    expect(screen.getByText(/Due/)).toBeInTheDocument();
  });

  it("shows the parent title and subtask progress when given", () => {
    renderWithProviders(
      <TicketCard
        ticket={ticket}
        lineage={["Flashcard v2"]}
        subtasks={{ done: 2, total: 5 }}
        now={NOW}
      />,
    );
    expect(screen.getByText(/Flashcard v2/)).toBeInTheDocument();
    expect(screen.getByText("2 / 5 subtasks")).toBeInTheDocument();
  });

  it("shows the estimate only when there is one", () => {
    const { rerender } = renderWithProviders(
      <TicketCard ticket={{ ...ticket, estimate_minutes: 30 }} now={NOW} />,
    );
    expect(screen.getByTitle("Estimate")).toHaveTextContent("½ h");
    rerender(<TicketCard ticket={ticket} now={NOW} />);
    expect(screen.queryByTitle("Estimate")).toBeNull();
  });

  it("shows a long lineage with the middle elided and the full chain on hover", () => {
    renderWithProviders(
      <TicketCard ticket={ticket} lineage={["Q4 launch", "Docs", "Release notes"]} now={NOW} />,
    );
    const lineage = screen.getByTitle("Q4 launch › Docs › Release notes");
    expect(lineage).toHaveTextContent("↳ Q4 launch › … › Release notes");
  });

  it("shows the comment count only when there are comments", () => {
    const { rerender } = renderWithProviders(
      <TicketCard ticket={{ ...ticket, comment_count: 3 }} now={NOW} />,
    );
    expect(screen.getByLabelText("3 comments")).toHaveTextContent("3");
    rerender(<TicketCard ticket={ticket} now={NOW} />);
    expect(screen.queryByLabelText(/comment/)).toBeNull();
  });
});
