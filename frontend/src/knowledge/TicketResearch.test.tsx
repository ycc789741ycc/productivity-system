import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  MATERIAL_ID,
  makeMaterial,
  makeMaterialSummary,
  makeTicketMaterial,
} from "../test/knowledge";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { TicketResearch } from "./TicketResearch";

const fetchMock = vi.fn();
const OTHER_ID = "11111111-2222-3333-4444-555555555555";

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

describe("TicketResearch", () => {
  it("lists the ticket's own and inherited materials and reads one in place", async () => {
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/tickets/t1/materials": {
          items: [
            makeTicketMaterial(),
            makeTicketMaterial({
              id: OTHER_ID,
              title: "Ticket schema notes",
              read_state: "read",
              linked_from: "ancestor",
              ancestor_ticket_id: "p1",
              ancestor_title: "Performance pass",
            }),
          ],
        },
        [`GET /api/v1/materials/${MATERIAL_ID}`]: makeMaterial(),
      }),
    );
    renderWithProviders(<TicketResearch ticketId="t1" />);

    expect(await screen.findByText("1 of 2 read")).toBeVisible();
    expect(screen.getByRole("link", { name: "Performance pass" })).toHaveAttribute(
      "href",
      "/tickets/p1",
    );
    // Only the ticket's own link can be removed here.
    expect(screen.getByRole("button", { name: "Unlink Postgres MVCC and vacuum" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Unlink Ticket schema notes" })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Postgres MVCC and vacuum" }));
    const panel = await screen.findByRole("region", { name: "Reading" });
    expect(await within(panel).findByText("VACUUM waits.")).toBeVisible();
    expect(within(panel).getByRole("link", { name: "Open in library" })).toBeVisible();
  });

  it("links a material picked from the library", async () => {
    let linked = false;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/tickets/t1/materials": () => ({
          items: linked ? [makeTicketMaterial({ id: OTHER_ID, title: "Indexes" })] : [],
        }),
        "GET /api/v1/materials": {
          items: [makeMaterialSummary({ id: OTHER_ID, title: "Indexes" })],
          total: 1,
        },
        [`PUT /api/v1/tickets/t1/materials/${OTHER_ID}`]: () => {
          linked = true;
          return undefined;
        },
      }),
    );
    renderWithProviders(<TicketResearch ticketId="t1" />);

    expect(await screen.findByText(/No research linked/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Link material" }));
    await userEvent.click(await screen.findByRole("button", { name: "Indexes" }));

    expect(await screen.findByRole("button", { name: "Unlink Indexes" })).toBeVisible();
  });
});
