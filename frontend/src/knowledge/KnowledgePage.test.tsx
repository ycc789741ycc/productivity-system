import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeGoal } from "../test/learning";
import { MATERIAL_ID, makeMaterialSummary } from "../test/knowledge";
import { makeTicket, routeFetch } from "../test/sprints";
import { renderWithProviders } from "../test/utils";
import { KnowledgePage } from "./KnowledgePage";

const fetchMock = vi.fn();

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

// What the Linked to filter offers.
const LINK_TARGETS = {
  "GET /api/v1/tickets": {
    items: [
      makeTicket({ id: "p1", title: "Performance pass" }),
      makeTicket({ id: "t2", title: "Stats query", parent_id: "p1" }),
    ],
    next_cursor: null,
  },
  "GET /api/v1/learning-goals": { items: [makeGoal()] },
  "GET /api/v1/learning-goals/g1": makeGoal(),
};

describe("KnowledgePage", () => {
  it("lists materials and filters them by read state, tag and text", async () => {
    const seen: URLSearchParams[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        ...LINK_TARGETS,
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
        ...LINK_TARGETS,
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
    fetchMock.mockImplementation(
      routeFetch({ ...LINK_TARGETS, "GET /api/v1/materials": { items: [], total: 0 } }),
    );
    renderWithProviders(<KnowledgePage />);

    expect(await screen.findByRole("heading", { name: "No materials yet" })).toBeVisible();
  });

  it("narrows the library to a project or a learning goal's skill", async () => {
    const seen: URLSearchParams[] = [];
    fetchMock.mockImplementation(
      routeFetch({
        ...LINK_TARGETS,
        "GET /api/v1/materials": (_: unknown, url: URL) => {
          seen.push(url.searchParams);
          return { items: [], total: 0 };
        },
      }),
    );
    renderWithProviders(<KnowledgePage />, { initialEntries: ["/knowledge?project=p1"] });

    const linkedTo = screen.getByRole("combobox", { name: "Linked to" });
    await vi.waitFor(() => expect(seen.at(-1)?.get("ticket_id")).toBe("p1"));
    expect(await screen.findByRole("option", { name: /Stats query/ })).toBeInTheDocument();

    await userEvent.selectOptions(linkedTo, "goal:g1");
    await vi.waitFor(() => expect(seen.at(-1)?.get("learning_goal_id")).toBe("g1"));
    expect(seen.at(-1)?.get("ticket_id")).toBeNull();

    const skill = await screen.findByRole("combobox", { name: "Skill" });
    await screen.findByRole("option", { name: "Backend" });
    await userEvent.selectOptions(skill, "backend");
    await vi.waitFor(() => {
      expect(seen.at(-1)?.get("learning_skill_id")).toBe("backend");
      expect(seen.at(-1)?.get("learning_goal_id")).toBeNull();
    });
    expect(await screen.findByRole("heading", { name: "Nothing matches" })).toBeVisible();
  });

  it("deletes the selected materials at once, after confirming", async () => {
    let shown = [
      makeMaterialSummary({ id: "m1", title: "First" }),
      makeMaterialSummary({ id: "m2", title: "Second" }),
      makeMaterialSummary({ id: "m3", title: "Third" }),
    ];
    let sent: unknown = null;
    fetchMock.mockImplementation(
      routeFetch({
        ...LINK_TARGETS,
        "GET /api/v1/materials": () => ({ items: shown, total: shown.length }),
        "POST /api/v1/materials/bulk-delete": (init: RequestInit | undefined) => {
          sent = JSON.parse(String(init?.body));
          shown = shown.filter((m) => m.id === "m3");
          return { deleted: 2 };
        },
      }),
    );
    renderWithProviders(<KnowledgePage />);

    await userEvent.click(await screen.findByRole("button", { name: "Select" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Select First" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Select Second" }));
    const bar = screen.getByRole("region", { name: "Selected materials" });
    expect(bar).toHaveTextContent("2 materials selected");
    await userEvent.click(within(bar).getByRole("button", { name: "Delete…" }));
    expect(within(bar).getByText(/Their links to tickets and skills go too/)).toBeVisible();
    await userEvent.click(within(bar).getByRole("button", { name: "Delete 2 materials" }));

    await vi.waitFor(() => expect(screen.queryByText("First")).toBeNull());
    expect(sent).toEqual({ ids: ["m1", "m2"] });
    expect(screen.getByText("Third")).toBeVisible();
    expect(screen.queryByRole("region", { name: "Selected materials" })).toBeNull();
  });

  it("selects every material shown in one click", async () => {
    fetchMock.mockImplementation(
      routeFetch({
        ...LINK_TARGETS,
        "GET /api/v1/materials": {
          items: [
            makeMaterialSummary({ id: "m1", title: "First" }),
            makeMaterialSummary({ id: "m2", title: "Second" }),
          ],
          total: 2,
        },
      }),
    );
    renderWithProviders(<KnowledgePage />);

    await userEvent.click(await screen.findByRole("button", { name: "Select" }));
    await userEvent.click(screen.getByRole("button", { name: "Select all 2 shown" }));
    expect(screen.getByRole("checkbox", { name: "Select First" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select Second" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Clear selection" })).toBeVisible();
  });
});
