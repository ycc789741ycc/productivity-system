import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeMaterial } from "../test/knowledge";
import { makeTicket, routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { NewMaterialPage } from "./NewMaterialPage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

describe("NewMaterialPage", () => {
  it("creates a material for the ticket it was opened from and returns to it", async () => {
    let sent: unknown = null;
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/tickets/p1": {
          ...makeTicket({ id: "p1", title: "Performance pass" }),
          ancestors: [],
        },
        "POST /api/v1/materials": (init: RequestInit | undefined) => {
          sent = JSON.parse(String(init?.body));
          return makeMaterial();
        },
      }),
    );
    renderWithProviders(
      <Routes>
        <Route path="/knowledge/new" element={<NewMaterialPage />} />
        <Route path="/tickets/:id" element={<p>Ticket page</p>} />
      </Routes>,
      { initialEntries: ["/knowledge/new?ticket=p1"] },
    );

    expect(await screen.findByText(/deleted with it unless you use it elsewhere/)).toBeVisible();
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "Query plan notes");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Ticket page")).toBeVisible();
    expect(sent).toMatchObject({ title: "Query plan notes", ticket_ids: ["p1"] });
  });
});
