import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { TicketActivity } from "./TicketActivity";
import type { Ticket, TicketComment, TicketEvent } from "./types";

const fetchMock = vi.fn();

const ticket: Ticket = {
  id: "t1",
  title: "Draft changelog",
  description: null,
  status: "Doing",
  priority: "Medium",
  parent_id: null,
  start_at: "2026-11-18T00:00:00Z",
  due_at: null,
  created_at: "2026-11-18T00:00:00Z",
  updated_at: "2026-11-18T00:00:00Z",
  resolved_at: null,
  archived_at: null,
  estimate_minutes: null,
  sprint_id: null,
  rank: 0,
  comment_count: 1,
};

const comment: TicketComment = {
  id: "c1",
  ticket_id: "t1",
  body: "Blocked on PR #212.",
  created_at: "2026-11-21T14:00:00Z",
  updated_at: "2026-11-21T14:00:00Z",
};

const created: TicketEvent = {
  id: "e1",
  kind: "created",
  from_status: null,
  to_status: "Open",
  changes: null,
  created_at: "2026-11-18T00:00:00Z",
};

function json(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function calls(method: string): [string, RequestInit][] {
  return fetchMock.mock.calls.filter(
    (call: unknown[]) => ((call[1] as RequestInit | undefined)?.method ?? "GET") === method,
  ) as [string, RequestInit][];
}

function onlyCall(method: string): [string, RequestInit] {
  const [call] = calls(method);
  if (!call) throw new Error(`no ${method} request`);
  return call;
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockImplementation((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url.includes("/comments") && method === "GET")
      return Promise.resolve(json({ items: [comment] }));
    if (url.includes("/events")) return Promise.resolve(json({ items: [created] }));
    if (method === "DELETE") return Promise.resolve(json(null, 204));
    return Promise.resolve(json(comment, method === "POST" ? 201 : 200));
  });
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

describe("TicketActivity", () => {
  it("shows comments and history in one stream, filterable by kind", async () => {
    renderWithProviders(<TicketActivity ticket={ticket} titles={new Map()} />);

    expect(await screen.findByText("Blocked on PR #212.")).toBeInTheDocument();
    expect(screen.getByText(/^Created/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Comments" }));
    expect(screen.queryByText(/^Created/)).toBeNull();
    expect(screen.getByText("Blocked on PR #212.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "History" }));
    expect(screen.queryByText("Blocked on PR #212.")).toBeNull();
    expect(screen.getByText(/^Created/)).toBeInTheDocument();
  });

  it("posts a comment with Ctrl+Enter and clears the box", async () => {
    renderWithProviders(<TicketActivity ticket={ticket} titles={new Map()} />);
    const box = screen.getByLabelText("Comment");
    expect(screen.getByRole("button", { name: "Comment" })).toBeDisabled();

    await userEvent.type(box, "Started outlining{Control>}{Enter}{/Control}");

    await waitFor(() => expect(calls("POST")).toHaveLength(1));
    const [url, init] = onlyCall("POST");
    expect(url).toContain("/api/v1/tickets/t1/comments");
    expect(JSON.parse(init.body as string)).toEqual({ body: "Started outlining" });
    await waitFor(() => expect(box).toHaveValue(""));
  });

  it("edits a comment in place", async () => {
    renderWithProviders(<TicketActivity ticket={ticket} titles={new Map()} />);
    await screen.findByText("Blocked on PR #212.");

    await userEvent.click(screen.getByRole("button", { name: "Comment actions" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Edit" }));
    const editor = screen.getByLabelText("Edit comment");
    await userEvent.clear(editor);
    await userEvent.type(editor, "Unblocked.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(calls("PATCH")).toHaveLength(1));
    const [url, init] = onlyCall("PATCH");
    expect(url).toContain("/api/v1/tickets/t1/comments/c1");
    expect(JSON.parse(init.body as string)).toEqual({ body: "Unblocked." });
  });

  it("deletes a comment only after confirming", async () => {
    renderWithProviders(<TicketActivity ticket={ticket} titles={new Map()} />);
    const item = (await screen.findByText("Blocked on PR #212.")).closest("li") as HTMLElement;

    await userEvent.click(within(item).getByRole("button", { name: "Comment actions" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Delete" }));
    expect(calls("DELETE")).toHaveLength(0);

    await userEvent.click(within(item).getByRole("button", { name: "Delete comment" }));
    await waitFor(() => expect(calls("DELETE")).toHaveLength(1));
    expect(onlyCall("DELETE")[0]).toContain("/api/v1/tickets/t1/comments/c1");
  });

  it("marks an edited comment", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url.includes("/comments")
          ? json({ items: [{ ...comment, updated_at: "2026-11-21T15:00:00Z" }] })
          : json({ items: [created] }),
      ),
    );
    renderWithProviders(<TicketActivity ticket={ticket} titles={new Map()} />);
    expect(await screen.findByText("· edited")).toBeInTheDocument();
  });

  it("renders a comment's Markdown", async () => {
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(
        url.includes("/comments")
          ? json({ items: [{ ...comment, body: "Blocked on **review**:\n\n- [PR](https://x.y)" }] })
          : json({ items: [created] }),
      ),
    );
    renderWithProviders(<TicketActivity ticket={ticket} titles={new Map()} />);
    expect((await screen.findByText("review")).tagName).toBe("STRONG");
    expect(screen.getByRole("link", { name: "PR" })).toHaveAttribute("href", "https://x.y");
  });
});
