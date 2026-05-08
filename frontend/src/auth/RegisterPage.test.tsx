import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RegisterPage } from "./RegisterPage";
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

function unauthenticated(): Response {
  return jsonResponse({ detail: "Not authenticated" }, 401);
}

async function fillForm(opts: { username: string; password: string; confirm?: string }) {
  await userEvent.type(screen.getByLabelText(/^Username/i), opts.username);
  await userEvent.type(screen.getByLabelText(/^Password/i), opts.password);
  await userEvent.type(screen.getByLabelText(/Confirm password/i), opts.confirm ?? opts.password);
}

describe("RegisterPage", () => {
  it("submits and creates an account on valid input", async () => {
    fetchMock
      .mockResolvedValueOnce(unauthenticated()) // initial useCurrentSession
      .mockResolvedValueOnce(
        jsonResponse({
          user: {
            id: "00000000-0000-0000-0000-000000000002",
            username: "alice",
            created_at: new Date().toISOString(),
          },
          session: {
            created_at: new Date().toISOString(),
            last_seen_at: new Date().toISOString(),
            expires_at: new Date(Date.now() + 3600_000).toISOString(),
          },
        }),
      );

    renderWithProviders(<RegisterPage />);
    await fillForm({ username: "alice", password: "hunter22hunter" });
    await userEvent.click(screen.getByRole("button", { name: /Create account/i }));

    await vi.waitFor(() => {
      const calls = fetchMock.mock.calls;
      const post = calls.find(
        (c) =>
          (c[1] as RequestInit | undefined)?.method === "POST" &&
          String(c[0]).endsWith("/api/v1/users"),
      );
      expect(post).toBeDefined();
    });
  });

  it("shows a friendly message on duplicate username (409)", async () => {
    fetchMock
      .mockResolvedValueOnce(unauthenticated())
      .mockResolvedValueOnce(jsonResponse({ detail: "Username is already taken" }, 409));

    renderWithProviders(<RegisterPage />);
    await fillForm({ username: "alice", password: "hunter22hunter" });
    await userEvent.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/already taken/i);
  });

  it("shows a clear error when passwords do not match", async () => {
    fetchMock.mockResolvedValueOnce(unauthenticated());

    renderWithProviders(<RegisterPage />);
    await fillForm({ username: "alice", password: "hunter22hunter", confirm: "different" });
    await userEvent.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Passwords do not match/i);
    // The bad-confirm case should not have hit the network.
    expect(
      fetchMock.mock.calls.filter((c) => (c[1] as RequestInit | undefined)?.method === "POST"),
    ).toHaveLength(0);
  });

  it("shows a clear error when username has invalid characters", async () => {
    fetchMock.mockResolvedValueOnce(unauthenticated());

    renderWithProviders(<RegisterPage />);
    await fillForm({ username: "with space", password: "hunter22hunter" });
    await userEvent.click(screen.getByRole("button", { name: /Create account/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Username:/i);
  });

  it.each([
    ["with @ symbol", "p@ssword123"],
    ["with multiple specials", "P@s$w0rd!#&"],
    ["with spaces", "two words long"],
    ["just at the minimum length", "abcdefgh"],
  ])("submits passwords %s", async (_label, pw) => {
    fetchMock.mockResolvedValueOnce(unauthenticated()).mockResolvedValueOnce(
      jsonResponse({
        user: {
          id: "00000000-0000-0000-0000-000000000099",
          username: "alice",
          created_at: new Date().toISOString(),
        },
        session: {
          created_at: new Date().toISOString(),
          last_seen_at: new Date().toISOString(),
          expires_at: new Date(Date.now() + 3600_000).toISOString(),
        },
      }),
    );

    renderWithProviders(<RegisterPage />);
    await fillForm({ username: "alice", password: pw });
    await userEvent.click(screen.getByRole("button", { name: /Create account/i }));

    await vi.waitFor(() => {
      const post = fetchMock.mock.calls.find(
        (c) =>
          (c[1] as RequestInit | undefined)?.method === "POST" &&
          String(c[0]).endsWith("/api/v1/users"),
      );
      expect(post).toBeDefined();
      const body = JSON.parse((post?.[1] as RequestInit).body as string);
      expect(body.password).toBe(pw);
    });
  });
});
