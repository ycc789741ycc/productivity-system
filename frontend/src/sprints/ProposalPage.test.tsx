import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeOverview, makeProposal, makeSprint, makeTicket, routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { ProposalPage } from "./ProposalPage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

const PROPOSAL = makeProposal({
  summary: "Tuesday and Wednesday are full of meetings.",
  capacity_adjustment_hours: -1.5,
  capacity_adjustment_note: "3 h more meetings than usual",
  entries: [
    {
      ticket_id: null,
      new_ticket: {
        title: "Reply to landlord",
        description: null,
        priority: "High",
        due_at: null,
        estimate_minutes: 60,
      },
      is_in_sprint: true,
      reasons: ["From Gmail", "Due Wed"],
      ticket: null,
      is_missing: false,
    },
    {
      ticket_id: "tax",
      new_ticket: null,
      is_in_sprint: true,
      reasons: ["Due Dec 15"],
      ticket: makeTicket({ id: "tax", title: "Quarterly tax filing", estimate_minutes: 240 }),
      is_missing: false,
    },
    {
      ticket_id: "api",
      new_ticket: null,
      is_in_sprint: false,
      reasons: ["Doesn't fit"],
      ticket: makeTicket({ id: "api", title: "Backlog API", estimate_minutes: 480 }),
      is_missing: false,
    },
  ],
});

describe("ProposalPage", () => {
  it("applies only what the user keeps checked", async () => {
    let applied: unknown = null;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/sprints/overview": makeOverview({ planned: makeSprint() }),
        "GET /api/v1/sprints/s15/proposals/pending": PROPOSAL,
        "POST /api/v1/sprint-proposals/p1/apply": (init: RequestInit | undefined) => {
          applied = JSON.parse(String(init?.body));
          return {
            proposal: { ...PROPOSAL, status: "Applied" },
            created_ticket_ids: ["n"],
            skipped_entries: [],
          };
        },
      }),
    );
    renderWithProviders(<ProposalPage />);

    expect(await screen.findByText("Reply to landlord")).toBeVisible();
    expect(screen.getByText("Tuesday and Wednesday are full of meetings.")).toBeVisible();
    expect(screen.getByText("New ticket")).toBeVisible();
    expect(screen.getByText("From Gmail")).toBeVisible();
    expect(screen.getByText(/Sprint 15 line · 5 h of 13.5 h/)).toBeVisible();

    await userEvent.click(screen.getByRole("checkbox", { name: /Capacity adjustment/ }));
    expect(screen.getByText(/Sprint 15 line · 5 h of 15 h/)).toBeVisible();
    await userEvent.click(screen.getByRole("checkbox", { name: "Accept: Quarterly tax filing" }));
    await userEvent.click(screen.getByRole("button", { name: "Apply 2 changes" }));

    await waitFor(() => expect(applied).not.toBeNull());
    expect(applied).toEqual({ is_adjustment_accepted: false, accepted_entries: [0, 2] });
  });

  it("explains how to get a proposal when none is waiting", async () => {
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/sprints/overview": makeOverview({ planned: makeSprint() }),
        "GET /api/v1/sprints/s15/proposals/pending": null,
      }),
    );
    renderWithProviders(<ProposalPage />);

    expect(await screen.findByText("No proposal waiting")).toBeVisible();
    expect(screen.getByText(/Ask ChatGPT to plan Sprint 15/)).toBeVisible();
  });
});
