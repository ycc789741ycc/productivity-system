import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TicketCard } from "./TicketCard";
import type { Ticket } from "./types";
import { renderWithProviders } from "../test/utils";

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
};

describe("TicketCard", () => {
  it("links to the ticket detail page and renders title + badges", () => {
    renderWithProviders(<TicketCard ticket={ticket} />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", `/tickets/${ticket.id}`);
    expect(screen.getByText(ticket.title)).toBeInTheDocument();
    expect(screen.getByLabelText("status Doing")).toBeInTheDocument();
    expect(screen.getByLabelText("priority High")).toBeInTheDocument();
  });

  it("falls back to a placeholder when description is null", () => {
    renderWithProviders(<TicketCard ticket={{ ...ticket, description: null }} />);
    expect(screen.getByText(/No description/i)).toBeInTheDocument();
  });
});
