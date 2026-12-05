import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/utils";
import { ApiTokensSection } from "./ApiTokensSection";
import type { ApiToken } from "./types";

const fetchMock = vi.fn();
const TOKENS_URL = "/api/v1/api-tokens";

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const EXISTING: ApiToken = {
  id: "tok-1",
  name: "ChatGPT",
  token_prefix: "pst_abc123",
  scopes: ["flashcards:create", "flashcards:tags:read"],
  created_at: "2026-11-01T10:00:00Z",
  last_used_at: null,
};

interface Mocks {
  tokens: ApiToken[];
  create?: { body: unknown; status?: number };
}

function mockApi({ tokens, create }: Mocks) {
  let current = [...tokens];
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === TOKENS_URL && method === "GET") return jsonResponse({ items: current });
    if (url === TOKENS_URL && method === "POST") {
      return jsonResponse(create?.body ?? {}, create?.status ?? 201);
    }
    if (url.startsWith(`${TOKENS_URL}/`) && method === "DELETE") {
      const id = decodeURIComponent(url.slice(TOKENS_URL.length + 1));
      current = current.filter((t) => t.id !== id);
      return new Response(null, { status: 204 });
    }
    throw new Error(`unexpected request: ${method} ${url}`);
  });
}

function calls(url: string, method: string): RequestInit[] {
  return fetchMock.mock.calls
    .filter(([u, init]) => u === url && ((init as RequestInit)?.method ?? "GET") === method)
    .map(([, init]) => init as RequestInit);
}

describe("ApiTokensSection", () => {
  it("shows an empty state when there are no tokens", async () => {
    mockApi({ tokens: [] });
    renderWithProviders(<ApiTokensSection />);
    expect(await screen.findByText(/No tokens yet/)).toBeInTheDocument();
  });

  it("lists tokens by name, prefix and what they can do, never the secret", async () => {
    mockApi({ tokens: [EXISTING] });
    renderWithProviders(<ApiTokensSection />);
    const row = await screen.findByRole("row", { name: "API token ChatGPT" });
    expect(within(row).getByText("pst_abc123…")).toBeInTheDocument();
    expect(within(row).getByText("Create flashcards")).toBeInTheDocument();
    expect(within(row).getByText("Read flashcard tags")).toBeInTheDocument();
    expect(within(row).getByText("Never")).toBeInTheDocument();
  });

  it("creates a token with the chosen scopes and shows the secret once", async () => {
    const user = userEvent.setup();
    mockApi({
      tokens: [],
      create: {
        body: { ...EXISTING, id: "tok-2", scopes: ["flashcards:create"], token: "pst_secret" },
      },
    });
    renderWithProviders(<ApiTokensSection />);
    await screen.findByText(/No tokens yet/);
    await user.click(screen.getByRole("button", { name: "New token" }));
    await user.type(screen.getByRole("textbox", { name: "Name" }), "  ChatGPT  ");
    await user.click(screen.getByRole("checkbox", { name: /Read flashcard tags/ }));
    await user.click(screen.getByRole("checkbox", { name: /Read tickets/ }));
    await user.click(screen.getByRole("checkbox", { name: /Create and edit tickets/ }));
    await user.click(screen.getByRole("checkbox", { name: /Read learning goals/ }));
    await user.click(screen.getByRole("checkbox", { name: /Save learning maps/ }));
    await user.click(screen.getByRole("checkbox", { name: /Score open answers/ }));
    await user.click(screen.getByRole("checkbox", { name: /Read reading materials/ }));
    await user.click(screen.getByRole("checkbox", { name: /Save reading materials/ }));
    await user.click(screen.getByRole("button", { name: "Create token" }));

    const notice = await screen.findByRole("status", { name: "New API token" });
    expect(within(notice).getByDisplayValue("pst_secret")).toBeInTheDocument();
    const [init] = calls(TOKENS_URL, "POST");
    expect(JSON.parse(init?.body as string)).toEqual({
      name: "ChatGPT",
      scopes: ["flashcards:create"],
    });

    await user.click(within(notice).getByRole("button", { name: "Done" }));
    expect(screen.queryByDisplayValue("pst_secret")).not.toBeInTheDocument();
  });

  it("offers the ticket scopes and labels them on a token", async () => {
    const user = userEvent.setup();
    mockApi({ tokens: [{ ...EXISTING, scopes: ["tickets:read", "tickets:write"] }] });
    renderWithProviders(<ApiTokensSection />);
    const row = await screen.findByRole("row", { name: "API token ChatGPT" });
    expect(within(row).getByText("Read tickets")).toBeInTheDocument();
    expect(within(row).getByText("Create and edit tickets")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "New token" }));
    expect(screen.getByRole("checkbox", { name: /Read tickets/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Create and edit tickets/ })).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: /delete/i })).not.toBeInTheDocument();
    for (const name of [/Read learning goals/, /Save learning maps/, /Score open answers/]) {
      expect(screen.getByRole("checkbox", { name })).toBeInTheDocument();
    }
  });

  it("cannot submit without a name or without any scope", async () => {
    const user = userEvent.setup();
    mockApi({ tokens: [] });
    renderWithProviders(<ApiTokensSection />);
    await screen.findByText(/No tokens yet/);
    await user.click(screen.getByRole("button", { name: "New token" }));
    const submit = screen.getByRole("button", { name: "Create token" });
    expect(submit).toBeDisabled();

    await user.type(screen.getByRole("textbox", { name: "Name" }), "x");
    expect(submit).toBeEnabled();
    for (const box of screen.getAllByRole("checkbox")) await user.click(box);
    expect(submit).toBeDisabled();
  });

  it("shows the server's reason when creation fails", async () => {
    const user = userEvent.setup();
    mockApi({
      tokens: [],
      create: { body: { detail: "You already have 20 tokens." }, status: 409 },
    });
    renderWithProviders(<ApiTokensSection />);
    await screen.findByText(/No tokens yet/);
    await user.click(screen.getByRole("button", { name: "New token" }));
    await user.type(screen.getByRole("textbox", { name: "Name" }), "x");
    await user.click(screen.getByRole("button", { name: "Create token" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You already have 20 tokens.");
  });

  it("revokes only after a confirmation naming the token", async () => {
    const user = userEvent.setup();
    mockApi({ tokens: [EXISTING] });
    renderWithProviders(<ApiTokensSection />);
    const row = await screen.findByRole("row", { name: "API token ChatGPT" });

    await user.click(within(row).getByRole("button", { name: "Revoke" }));
    expect(calls(`${TOKENS_URL}/tok-1`, "DELETE")).toHaveLength(0);
    expect(within(row).getByRole("note")).toHaveTextContent("“ChatGPT” stops working");

    await user.click(within(row).getByRole("button", { name: "Revoke “ChatGPT”" }));
    await waitFor(() => expect(calls(`${TOKENS_URL}/tok-1`, "DELETE")).toHaveLength(1));
    expect(await screen.findByText(/No tokens yet/)).toBeInTheDocument();
  });

  it("can back out of revoking", async () => {
    const user = userEvent.setup();
    mockApi({ tokens: [EXISTING] });
    renderWithProviders(<ApiTokensSection />);
    const row = await screen.findByRole("row", { name: "API token ChatGPT" });
    await user.click(within(row).getByRole("button", { name: "Revoke" }));
    await user.click(within(row).getByRole("button", { name: "Cancel" }));
    expect(within(row).getByRole("button", { name: "Revoke" })).toBeInTheDocument();
    expect(calls(`${TOKENS_URL}/tok-1`, "DELETE")).toHaveLength(0);
  });
});
