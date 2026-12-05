import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MATERIAL_ID, makeMaterial } from "../test/knowledge";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { MaterialPage } from "./MaterialPage";

const fetchMock = vi.fn();
const PATH = `/api/v1/materials/${MATERIAL_ID}`;

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function renderPage(hash = "") {
  return renderWithProviders(
    <Routes>
      <Route path="/knowledge/:id" element={<MaterialPage />} />
      <Route path="/knowledge" element={<p>Library</p>} />
    </Routes>,
    { initialEntries: [`/knowledge/${MATERIAL_ID}${hash}`] },
  );
}

describe("MaterialPage", () => {
  it("shows the body with section anchors, its sources, tickets and tests", async () => {
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    fetchMock.mockImplementation(
      routeFetch({
        [`GET ${PATH}`]: makeMaterial({
          created_for: { kind: "goal", id: "g1", title: "Postgres internals" },
          citations: [
            {
              learning_skill_id: "s1",
              skill_title: "MVCC",
              question_number: 2,
              section: "the-xmin-horizon",
              section_title: "The xmin horizon",
            },
          ],
        }),
      }),
    );
    renderPage("#the-xmin-horizon");

    const heading = await screen.findByRole("heading", { level: 2, name: "The xmin horizon" });
    expect(heading).toHaveAttribute("id", "the-xmin-horizon");
    expect(scrolled).toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "Postgres docs" })).toHaveAttribute(
      "href",
      "https://www.postgresql.org/docs/current/mvcc.html",
    );
    expect(screen.getByRole("link", { name: "Slow stats query" })).toHaveAttribute(
      "href",
      "/tickets/t1",
    );
    expect(screen.getByText(/MVCC · question 2/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Postgres internals" })).toHaveAttribute(
      "href",
      "/learn/goals/g1",
    );
    expect(screen.getByText(/deleted with it unless used elsewhere/)).toBeVisible();
    expect(screen.getByText("Saved by ChatGPT", { exact: false })).toBeVisible();
  });

  it("toggles read state and edits the material", async () => {
    const sent: unknown[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        [`GET ${PATH}`]: makeMaterial(),
        [`PUT ${PATH}/read`]: () => {
          sent.push("read");
          return makeMaterial({ read_state: "read" });
        },
        [`PATCH ${PATH}`]: (init: RequestInit | undefined) => {
          sent.push(JSON.parse(String(init?.body)));
          return makeMaterial();
        },
      }),
    );
    renderPage();

    await userEvent.click(await screen.findByRole("button", { name: "Mark read" }));
    await userEvent.click(screen.getByRole("button", { name: "Edit" }));
    const tags = screen.getByRole("textbox", { name: "Tags" });
    await userEvent.clear(tags);
    await userEvent.type(tags, "postgres, Performance");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await vi.waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[0]).toBe("read");
    expect(sent[1]).toMatchObject({
      expected_updated_at: "2026-12-01T09:00:00Z",
      title: "Postgres MVCC and vacuum",
      tags: ["postgres", "Performance"],
      sources: [
        { url: "https://www.postgresql.org/docs/current/mvcc.html", title: "Postgres docs" },
      ],
    });
  });

  it("keeps the user's edit and explains when ChatGPT changed the material meanwhile", async () => {
    const routes = routeFetch({ [`GET ${PATH}`]: makeMaterial() });
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "PATCH"
        ? new Response(JSON.stringify({ detail: "This material changed since you read it" }), {
            status: 409,
            headers: { "content-type": "application/json" },
          })
        : routes(input, init),
    );
    renderPage();

    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const title = screen.getByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /changed while you were editing \(ChatGPT may have updated it\)/,
    );
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("My title");
  });

  it("deletes after confirming and returns to the library", async () => {
    fetchMock.mockImplementation(
      routeFetch({ [`GET ${PATH}`]: makeMaterial(), [`DELETE ${PATH}`]: undefined }),
    );
    renderPage();

    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

    expect(await screen.findByText("Library")).toBeVisible();
  });
});
