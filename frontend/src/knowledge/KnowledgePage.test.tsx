import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MATERIAL_ID, makeMaterialSummary } from "../test/knowledge";
import { routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { KnowledgePage } from "./KnowledgePage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

describe("KnowledgePage", () => {
  it("lists materials and filters them by read state, tag and text", async () => {
    const seen: URLSearchParams[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/materials": (_: unknown, url: URL) => {
          seen.push(url.searchParams);
          return { items: [makeMaterialSummary()], total: 1 };
        },
      }),
    );
    renderWithProviders(<KnowledgePage />);

    const link = await screen.findByRole("link", { name: "Postgres MVCC and vacuum" });
    expect(link).toHaveAttribute("href", `/knowledge/${MATERIAL_ID}`);
    expect(screen.getByText("Unread", { selector: ".badge" })).toBeVisible();
    expect(screen.getByText("From ChatGPT")).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Unread" }));
    await userEvent.click(screen.getByRole("button", { name: "#postgres" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "Search materials" }), "xmin");

    await vi.waitFor(() => {
      const last = seen.at(-1);
      expect(last?.get("read")).toBe("unread");
      expect(last?.get("tag")).toBe("postgres");
      expect(last?.get("q")).toBe("xmin");
    });
  });

  it("marks a material read from the list", async () => {
    const calls: string[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        "GET /api/v1/materials": { items: [makeMaterialSummary()], total: 1 },
        [`PUT /api/v1/materials/${MATERIAL_ID}/read`]: () => {
          calls.push("read");
          return makeMaterialSummary({ read_state: "read" });
        },
      }),
    );
    renderWithProviders(<KnowledgePage />);

    await userEvent.click(await screen.findByRole("button", { name: "Mark read" }));

    expect(calls).toEqual(["read"]);
  });

  it("explains how materials arrive when there are none", async () => {
    fetchMock.mockImplementation(routeFetch({ "GET /api/v1/materials": { items: [], total: 0 } }));
    renderWithProviders(<KnowledgePage />);

    expect(await screen.findByRole("heading", { name: "No materials yet" })).toBeVisible();
  });
});
