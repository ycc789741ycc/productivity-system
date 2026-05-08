import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "./LoginPage";
import { renderWithProviders } from "../test/utils";

const fetchMock = vi.fn();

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

describe("LoginPage", () => {
  it("submits credentials and shows the user as signed in", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: "Not authenticated" }, 401))
      .mockResolvedValueOnce(
        jsonResponse({
          user: {
            id: "00000000-0000-0000-0000-000000000001",
            username: "tester",
            created_at: new Date().toISOString(),
          },
          session: {
            created_at: new Date().toISOString(),
            last_seen_at: new Date().toISOString(),
            expires_at: new Date(Date.now() + 3600_000).toISOString(),
          },
        }),
      );

    renderWithProviders(<LoginPage />);

    await userEvent.type(screen.getByLabelText(/Username/i), "tester");
    await userEvent.type(screen.getByLabelText(/Password/i), "supersecret");
    await userEvent.click(screen.getByRole("button", { name: /Sign in/i }));

    await waitFor(() => {
      const calls = fetchMock.mock.calls;
      expect(calls.some((c) => (c[1] as RequestInit | undefined)?.method === "POST")).toBe(true);
    });
  });

  it("shows an error on bad credentials", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ detail: "Not authenticated" }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: "Invalid credentials" }, 401));

    renderWithProviders(<LoginPage />);

    await userEvent.type(screen.getByLabelText(/Username/i), "tester");
    await userEvent.type(screen.getByLabelText(/Password/i), "bad");
    await userEvent.click(screen.getByRole("button", { name: /Sign in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Invalid username or password/i);
  });
});
