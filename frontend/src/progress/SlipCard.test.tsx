import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { makeTicketStats } from "../test/ticketStats";
import { renderWithProviders } from "../test/utils";
import { SlipCard } from "./SlipCard";
import type { SlipSummary } from "./types";

const EMPTY = makeTicketStats().slip;

const SLIPPED: SlipSummary = {
  ...EMPTY,
  finished_count: 4,
  finished_hours: 10,
  late_count: 3,
  late_hours: 8,
  median_slip_days: 1.5,
  average_slip_days: 2.25,
  max_slip_days: 6,
  previous_median_slip_days: 0.8,
  buckets: [
    { key: "on_time", count: 1, hours: 2 },
    { key: "under_1_day", count: 1, hours: 2 },
    { key: "1_to_3_days", count: 1, hours: 2 },
    { key: "3_to_7_days", count: 1, hours: 4 },
    { key: "over_7_days", count: 0, hours: 0 },
  ],
  tickets: [
    {
      ticket_id: "t-1",
      title: "Migrate stats endpoint",
      priority: "High",
      estimate_minutes: 240,
      due_at: "2026-11-12T00:00:00Z",
      resolved_at: "2026-11-19T00:00:00Z",
      slip_days: 6,
    },
  ],
  open_late_count: 2,
  open_max_slip_days: 4,
};

function renderCard(slip: SlipSummary, unit: "tickets" | "hours" = "tickets") {
  return renderWithProviders(<SlipCard slip={slip} unit={unit} />);
}

describe("SlipCard", () => {
  it("shows how late finishes were, in tickets", () => {
    renderCard(SLIPPED);
    const card = screen.getByRole("region", { name: "Due-date slip" });

    expect(within(card).getByText("3 of 4 late")).toBeInTheDocument();
    expect(within(card).getByText("+1.5 d")).toBeInTheDocument();
    expect(within(card).getByText("+2.3 d")).toBeInTheDocument();
    expect(within(card).getByText(/vs \+0.8 d the period before \(later\)/)).toBeInTheDocument();
    expect(within(card).getByText("oldest +4 d")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /Migrate stats endpoint/ })).toHaveAttribute(
      "href",
      "/tickets/t-1",
    );
  });

  it("weights by estimate in hours", () => {
    renderCard(SLIPPED, "hours");
    expect(screen.getByText("8 h of 10 h late")).toBeInTheDocument();
  });

  it("charts the weekly median", () => {
    renderCard(SLIPPED);
    expect(screen.getByRole("img", { name: /Median days late per week/ })).toBeInTheDocument();
  });

  it("explains itself when nothing with a due date finished", () => {
    renderCard(EMPTY);
    expect(screen.getByText("nothing with a due date finished")).toBeInTheDocument();
    expect(screen.getByText(/show how late they finished here/)).toBeInTheDocument();
  });
});
